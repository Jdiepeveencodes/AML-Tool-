"""Synthetic customers, accounts, merchants, counterparties, and enrolled devices."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from faker import Faker

from sentinel.config import Settings
from sentinel.data.constants import (
    EMAIL_DOMAIN,
    EVENT_PAYEE_ON_FILE,
    FICTIONAL_INSTITUTIONS,
    LOCATIONS,
    MERCHANT_CATEGORIES,
    SEGMENT_OPENING_CENTS,
    SEGMENT_PAYROLL_CENTS,
    SEGMENT_TYPICAL_DEBIT_CENTS,
)
from sentinel.exceptions import GenerationError


@dataclass
class CustomerBehavior:
    """Stable spending context for one checking account. Not written to the database."""

    customer_id: int
    checking_account_id: int
    segment: str
    typical_debit_cents: int
    payroll_cents: int
    home_city: str
    home_state: str
    home_region: str
    enrolled_device_id: int
    familiar_merchant_ids: list[int]
    payroll_counterparty_id: int
    biller_counterparty_ids: list[int]
    friend_counterparty_id: int


@dataclass
class World:
    """Reference data produced before transactions are simulated."""

    customers: pd.DataFrame
    accounts: pd.DataFrame
    merchants: pd.DataFrame
    counterparties: pd.DataFrame
    devices: list[dict[str, object]] = field(default_factory=list)
    events: list[dict[str, object]] = field(default_factory=list)
    behaviors: dict[int, CustomerBehavior] = field(default_factory=dict)
    merchant_by_id: dict[int, dict[str, object]] = field(default_factory=dict)
    merchants_by_state: dict[str, list[int]] = field(default_factory=dict)
    atm_device_by_city: dict[tuple[str, str], int] = field(default_factory=dict)
    person_ids: list[int] = field(default_factory=list)
    business_ids: list[int] = field(default_factory=list)
    next_device_id: int = 1
    next_event_id: int = 1


def build_world(settings: Settings) -> World:
    """Build reference data from the configured seed.

    The generator is independent of transaction simulation so adding a draw
    here does not shift transaction amounts.
    """
    rng = np.random.default_rng(settings.seed)
    faker = Faker("en_US")
    faker.seed_instance(settings.seed)
    start = settings.simulation_end - timedelta(days=settings.profile.period_days)
    merchants = _merchants(settings.profile.n_merchants, faker)
    counterparties, pools = _counterparties(settings.profile.n_counterparties, faker, rng)
    world = World(
        customers=pd.DataFrame(),
        accounts=pd.DataFrame(),
        merchants=pd.DataFrame(merchants),
        counterparties=pd.DataFrame(counterparties),
        merchant_by_id={int(row["merchant_id"]): row for row in merchants},
        merchants_by_state=_group_ids(merchants, "merchant_id", "state"),
        person_ids=pools["person"],
        business_ids=pools["business"],
    )
    _atm_devices(world, start)
    customers, accounts = _customers_and_accounts(settings, rng, faker, start, world, pools)
    world.customers = pd.DataFrame(customers)
    world.accounts = pd.DataFrame(accounts)
    if world.merchants.empty or world.customers.empty:
        raise GenerationError("World generation produced no customers or merchants.")
    return world


def _merchants(count: int, faker: Faker) -> list[dict[str, object]]:
    if count < len(LOCATIONS):
        raise GenerationError(
            f"n_merchants must be at least {len(LOCATIONS)} so every simulated city has a merchant."
        )
    rows: list[dict[str, object]] = []
    for merchant_id in range(1, count + 1):
        city, state, region = LOCATIONS[(merchant_id - 1) % len(LOCATIONS)]
        category, mcc = MERCHANT_CATEGORIES[(merchant_id - 1) % len(MERCHANT_CATEGORIES)]
        rows.append(
            {
                "merchant_id": merchant_id,
                "merchant_name": f"{faker.company()} {merchant_id}",
                "mcc": mcc,
                "category": category,
                "city": city,
                "state": state,
                "region": region,
            }
        )
    return rows


def _counterparties(
    count: int,
    faker: Faker,
    rng: np.random.Generator,
) -> tuple[list[dict[str, object]], dict[str, list[int]]]:
    payroll_n, biller_n, person_n, business_n = _pool_sizes(count)
    kinds = [("payroll_processor", payroll_n), ("biller", biller_n), ("person", person_n)] + [
        ("business", business_n)
    ]
    rows: list[dict[str, object]] = []
    pools: dict[str, list[int]] = {
        "payroll_processor": [],
        "biller": [],
        "person": [],
        "business": [],
    }
    next_id = 1
    for kind, size in kinds:
        for _ in range(size):
            city, state, region = LOCATIONS[int(rng.integers(0, len(LOCATIONS)))]
            institution = FICTIONAL_INSTITUTIONS[int(rng.integers(0, len(FICTIONAL_INSTITUTIONS)))]
            if kind == "person":
                display = faker.name()
            else:
                display = f"{faker.company()} {next_id}"
            rows.append(
                {
                    "counterparty_id": next_id,
                    "counterparty_type": kind,
                    "display_name": display,
                    "institution_name": institution,
                    "city": city,
                    "state": state,
                    "region": region,
                }
            )
            pools[kind].append(next_id)
            next_id += 1
    return rows, pools


def _pool_sizes(count: int) -> tuple[int, int, int, int]:
    payroll = max(4, count // 10)
    biller = max(6, count // 5)
    person = max(8, count // 2)
    if payroll + biller + person >= count - 4:
        person = count - payroll - biller - 4
    business = count - payroll - biller - person
    if min(payroll, biller, person, business) < 4:
        raise GenerationError("n_counterparties is too small to build payee pools.")
    return payroll, biller, person, business


def _atm_devices(world: World, start: datetime) -> None:
    seen_at = start - timedelta(days=500)
    for city, state, _region in LOCATIONS:
        device_id = world.next_device_id
        world.next_device_id += 1
        world.devices.append(
            {
                "device_id": device_id,
                "customer_id": None,
                "device_type": "atm_terminal",
                "os_family": "atm_firmware",
                "fingerprint": f"sim-atm-{device_id:06d}",
                "first_seen_at": seen_at,
                "enrolled_at": None,
            }
        )
        world.atm_device_by_city[(city, state)] = device_id


def _customers_and_accounts(
    settings: Settings,
    rng: np.random.Generator,
    faker: Faker,
    start: datetime,
    world: World,
    pools: dict[str, list[int]],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    customers: list[dict[str, object]] = []
    accounts: list[dict[str, object]] = []
    account_id = 1
    for customer_id in range(1, settings.profile.n_customers + 1):
        city, state, region = LOCATIONS[int(rng.integers(0, len(LOCATIONS)))]
        segment = _segment(int(rng.integers(0, 100)))
        customer_since = start - timedelta(days=int(rng.integers(400, 4200)))
        opened_at = customer_since + timedelta(days=int(rng.integers(1, 21)))
        state_index = next(index for index, loc in enumerate(LOCATIONS) if loc[1] == state)
        customers.append(
            {
                "customer_id": customer_id,
                "full_name": faker.name(),
                "email": f"customer{customer_id}@{EMAIL_DOMAIN}",
                "phone": f"555-010-{customer_id:04d}",
                "street_address": f"{100 + customer_id} Example Avenue",
                "city": city,
                "state": state,
                "postal_code": f"{state_index + 10:02d}{(customer_id % 100):02d}1",
                "region": region,
                "segment": segment,
                "customer_since": customer_since,
                "status": "active",
            }
        )
        checking_id = account_id
        accounts.append(_account(account_id, customer_id, "checking", opened_at, segment))
        account_id += 1
        if int(rng.integers(0, 100)) < 35:
            accounts.append(_account(account_id, customer_id, "savings", opened_at, segment))
            account_id += 1
        device_id = _enroll_device(world, customer_id, opened_at + timedelta(days=1), customer_id)
        familiar = _familiar_merchants(rng, world.merchants_by_state[state])
        biller_ids = _pick_two(pools["biller"], customer_id)
        behavior = CustomerBehavior(
            customer_id=customer_id,
            checking_account_id=checking_id,
            segment=segment,
            typical_debit_cents=SEGMENT_TYPICAL_DEBIT_CENTS[segment],
            payroll_cents=SEGMENT_PAYROLL_CENTS[segment],
            home_city=city,
            home_state=state,
            home_region=region,
            enrolled_device_id=device_id,
            familiar_merchant_ids=familiar,
            payroll_counterparty_id=pools["payroll_processor"][
                customer_id % len(pools["payroll_processor"])
            ],
            biller_counterparty_ids=biller_ids,
            friend_counterparty_id=pools["person"][customer_id % len(pools["person"])],
        )
        world.behaviors[checking_id] = behavior
        _payee_events(world, behavior, opened_at + timedelta(days=2))
    return customers, accounts


def _account(
    account_id: int,
    customer_id: int,
    account_type: str,
    opened_at: datetime,
    segment: str,
) -> dict[str, object]:
    opening = SEGMENT_OPENING_CENTS[segment]
    if account_type == "savings":
        opening = opening // 2
    return {
        "account_id": account_id,
        "customer_id": customer_id,
        "account_type": account_type,
        "account_number_masked": f"****{account_id % 10000:04d}",
        "opened_at": opened_at,
        "status": "active",
        "currency": "USD",
        "opening_balance_cents": opening,
        "current_balance_cents": opening,
    }


def _enroll_device(world: World, customer_id: int, enrolled_at: datetime, salt: int) -> int:
    device_id = world.next_device_id
    world.next_device_id += 1
    mobile = salt % 2 == 0
    world.devices.append(
        {
            "device_id": device_id,
            "customer_id": customer_id,
            "device_type": "mobile_app" if mobile else "online_banking",
            "os_family": "ios" if mobile else "windows",
            "fingerprint": f"sim-device-{device_id:06d}",
            "first_seen_at": enrolled_at,
            "enrolled_at": enrolled_at,
        }
    )
    return device_id


def _payee_events(world: World, behavior: CustomerBehavior, event_at: datetime) -> None:
    payees = [
        behavior.payroll_counterparty_id,
        *behavior.biller_counterparty_ids,
        behavior.friend_counterparty_id,
    ]
    for counterparty_id in payees:
        event_id = world.next_event_id
        world.next_event_id += 1
        world.events.append(
            {
                "event_id": event_id,
                "account_id": behavior.checking_account_id,
                "customer_id": behavior.customer_id,
                "counterparty_id": counterparty_id,
                "event_type": EVENT_PAYEE_ON_FILE,
                "event_at": event_at,
                "channel": "system",
                "details": json.dumps({"relationship": "payee_on_file"}),
            }
        )


def _familiar_merchants(rng: np.random.Generator, local_ids: list[int]) -> list[int]:
    if len(local_ids) < 2:
        raise GenerationError("Each customer state needs at least two merchants.")
    take = min(3, len(local_ids) - 1)
    chosen = rng.choice(np.array(local_ids), size=take, replace=False)
    return [int(merchant_id) for merchant_id in chosen]


def _pick_two(pool: list[int], customer_id: int) -> list[int]:
    first = pool[customer_id % len(pool)]
    second = pool[(customer_id + 1) % len(pool)]
    if second == first:
        second = pool[(customer_id + 2) % len(pool)]
    return [first, second]


def _segment(roll: int) -> str:
    if roll < 70:
        return "mass_market"
    if roll < 85:
        return "affluent"
    if roll < 95:
        return "student"
    return "small_business"


def _group_ids(
    rows: list[dict[str, object]],
    id_key: str,
    group_key: str,
) -> dict[str, list[int]]:
    grouped: dict[str, list[int]] = {}
    for row in rows:
        grouped.setdefault(str(row[group_key]), []).append(int(row[id_key]))
    return grouped
