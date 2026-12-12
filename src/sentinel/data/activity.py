"""Simulate legitimate activity, confirmed fraud, and suspected activity.

Confirmed-fraud rows share channels, types, and decline reasons with
legitimate rows. Suspected money mule activity, suspected money laundering,
and other unresolved suspicion are labeled separately and are not confirmed
fraud. Typology tags describe the simulated scenario; they are not instructions.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from sentinel.config import Settings
from sentinel.data.allocation import distribute_with_minimum, expand_categories
from sentinel.data.constants import (
    BEHAVIORAL_INDICATORS,
    CHANNEL_ACH,
    CHANNEL_ATM,
    CHANNEL_DEBIT_CARD,
    CHANNEL_MOBILE_DEPOSIT,
    CHANNEL_P2P,
    CHANNEL_WIRE,
    DECLINE_REASONS,
    DIRECTION_CREDIT,
    DIRECTION_DEBIT,
    EVENT_DEVICE_BOUND,
    EVENT_PASSWORD_RESET,
    EVENT_PHONE_CHANGE,
    LABEL_CONFIRMED,
    LABEL_LEGITIMATE,
    LABEL_SUSPECTED,
    LOCATIONS,
    MIN_LEGIT_PER_ACCOUNT,
    OVERLAP_HIGH_VALUE,
    OVERLAP_NEW_COUNTERPARTY,
    OVERLAP_NEW_DEVICE,
    OVERLAP_PATTERNS,
    OVERLAP_PROFILE_CHANGE,
    OVERLAP_TRAVEL,
    STATUS_DECLINED,
    STATUS_POSTED,
    SUSPICION_LAUNDERING,
    SUSPICION_MULE,
    SUSPICION_NONE,
    SUSPICION_ORDER,
    SUSPICION_OTHER,
    SUSPICION_WEIGHTS,
    TYPE_ACH_CREDIT,
    TYPE_ACH_DEBIT,
    TYPE_ATM_DEPOSIT,
    TYPE_ATM_WITHDRAWAL,
    TYPE_CHECK_DEPOSIT,
    TYPE_CNP,
    TYPE_P2P_RECEIVED,
    TYPE_P2P_SENT,
    TYPE_PURCHASE,
    TYPE_WIRE_IN,
    TYPE_WIRE_OUT,
    TYPOLOGY_ACCOUNT_TAKEOVER,
    TYPOLOGY_ACH,
    TYPOLOGY_ATM,
    TYPOLOGY_CNP,
    TYPOLOGY_ELDER,
    TYPOLOGY_MOBILE,
    TYPOLOGY_ORDER,
    TYPOLOGY_WEIGHTS,
    TYPOLOGY_WIRE,
)
from sentinel.data.labels import build_labels
from sentinel.data.world import CustomerBehavior, World
from sentinel.exceptions import GenerationError

TRANSACTION_COLUMNS = [
    "transaction_id",
    "account_id",
    "timestamp",
    "amount_cents",
    "currency",
    "transaction_type",
    "transaction_direction",
    "merchant_id",
    "counterparty_id",
    "device_id",
    "location",
    "location_city",
    "location_state",
    "location_region",
    "channel",
    "requested_status",
    "decline_reason",
]

COVERAGE_TYPES = (
    TYPE_WIRE_OUT,
    TYPE_CNP,
    TYPE_ATM_WITHDRAWAL,
    TYPE_CHECK_DEPOSIT,
    TYPE_P2P_SENT,
    TYPE_P2P_RECEIVED,
    TYPE_ACH_DEBIT,
    TYPE_WIRE_IN,
    TYPE_ATM_DEPOSIT,
)


def build_activity(
    settings: Settings,
    world: World,
    *,
    typology_counts: dict[str, int] | None = None,
    suspicion_counts: dict[str, int] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return transactions, labels, devices, and account events.

    Transaction rows do not contain label columns. ``requested_status`` is
    retained for the posting step and removed before the database load.
    """
    profile = settings.profile
    copies = overlap_copies(profile.n_customers, profile.n_confirmed_fraud)
    _check_capacity(
        profile.n_customers,
        profile.n_legitimate,
        profile.n_confirmed_fraud,
        profile.n_suspected_activity,
        copies,
    )
    rng = np.random.default_rng(settings.seed)
    start = settings.simulation_end - timedelta(days=profile.period_days)
    start_s = _epoch(start)
    end_s = _epoch(settings.simulation_end)
    behaviors = world.behaviors
    account_ids = sorted(behaviors)
    roles = _assign_roles(
        rng, account_ids, profile.n_confirmed_fraud, profile.n_suspected_activity, copies
    )
    weights = [float(value) + 0.25 for value in rng.random(len(account_ids))]
    counts = distribute_with_minimum(profile.n_legitimate, weights, MIN_LEGIT_PER_ACCOUNT)
    count_by_account = dict(zip(account_ids, counts, strict=True))
    fraud_types = (
        _expand_counts(typology_counts, profile.n_confirmed_fraud, TYPOLOGY_ORDER)
        if typology_counts is not None
        else expand_categories(
            TYPOLOGY_WEIGHTS,
            profile.n_confirmed_fraud,
            TYPOLOGY_ORDER,
            at_least_one=True,
        )
    )
    suspicion_types = (
        _expand_counts(suspicion_counts, profile.n_suspected_activity, SUSPICION_ORDER)
        if suspicion_counts is not None
        else expand_categories(
            SUSPICION_WEIGHTS,
            profile.n_suspected_activity,
            SUSPICION_ORDER,
            at_least_one=profile.n_suspected_activity > 0,
        )
    )
    fraud_type_by_account = dict(zip(sorted(roles["fraud"]), fraud_types, strict=True))
    suspicion_by_account = dict(zip(sorted(roles["suspected"]), suspicion_types, strict=True))

    drafts_by_account: dict[int, list[dict[str, object]]] = {}
    for account_id in account_ids:
        behavior = behaviors[account_id]
        anchored = account_id in roles["anchored"]
        drafts = _legit_drafts(rng, world, behavior, count_by_account[account_id], anchored)
        times = _unique_times(rng, len(drafts), start_s, end_s)
        for draft, stamp in zip(drafts, times, strict=True):
            draft["timestamp"] = stamp
        drafts_by_account[account_id] = drafts

    _assign_payroll(drafts_by_account, behaviors)
    _apply_coverage(world, drafts_by_account, sorted(roles["fraud"]))
    _apply_overlap(rng, world, drafts_by_account, roles["overlap"])
    specials: list[dict[str, object]] = []
    typology_seen: dict[str, int] = {}
    for account_id in sorted(roles["fraud"]):
        typology = fraud_type_by_account[account_id]
        index = typology_seen.get(typology, 0)
        typology_seen[typology] = index + 1
        specials.append(
            _fraud_draft(
                rng,
                world,
                behaviors[account_id],
                typology,
                guarantee=index < copies,
                stamp=_scenario_time(rng, drafts_by_account[account_id], start_s, end_s),
            )
        )
    for account_id in sorted(roles["suspected"]):
        _apply_suspicion_context(
            world,
            behaviors[account_id],
            drafts_by_account[account_id],
            suspicion_by_account[account_id],
        )
        specials.append(
            _suspected_draft(
                world,
                behaviors[account_id],
                drafts_by_account[account_id],
                suspicion_by_account[account_id],
                _scenario_time(rng, drafts_by_account[account_id], start_s, end_s),
            )
        )

    flat = [draft for account_id in account_ids for draft in drafts_by_account[account_id]]
    flat.extend(specials)
    _force_shared_declines(flat)
    flat.sort(
        key=lambda draft: (draft["timestamp"], draft["account_id"], str(draft["transaction_type"]))
    )
    for transaction_id, draft in enumerate(flat, start=1):
        draft["transaction_id"] = transaction_id
    transactions = pd.DataFrame(flat)
    labels = build_labels(transactions, settings.simulation_end)
    transactions = transactions.drop(
        columns=["label_role", "fraud_typology", "suspicion_type", "protect"]
    )
    transactions = transactions[TRANSACTION_COLUMNS]
    devices = pd.DataFrame(world.devices)
    events = pd.DataFrame(world.events)
    return transactions, labels, devices, events


def _expand_counts(counts: dict[str, int], total: int, order: tuple[str, ...]) -> list[str]:
    """Expand an exact count map into labels. The caller owns the allocation."""
    unknown = [key for key in counts if key not in order]
    missing = [key for key in order if key not in counts]
    if unknown or missing:
        raise GenerationError("Scenario counts do not match the required categories.")
    if any(counts[key] < 0 for key in order):
        raise GenerationError("Scenario counts cannot be negative.")
    expanded: list[str] = []
    for key in order:
        expanded.extend([key] * counts[key])
    if len(expanded) != total:
        raise GenerationError("Scenario counts do not match the class total.")
    return expanded


def overlap_copies(n_customers: int, n_fraud: int) -> int:
    """How many copies of each overlap pattern to force.

    Small books get one copy so tests stay fast. The baseline book gets ten
    so a single row cannot be the only example of a shared behavior.
    """
    if n_customers < 500 or n_fraud < 70:
        return 1
    return 10


def _check_capacity(
    n_customers: int,
    n_legitimate: int,
    n_fraud: int,
    n_suspected: int,
    copies: int,
) -> None:
    reserved = n_fraud + n_suspected + len(OVERLAP_PATTERNS) * copies
    if n_customers < reserved:
        raise GenerationError(
            "Profile needs at least "
            f"{reserved} customers for fraud, suspicion, and overlap accounts."
        )
    if n_legitimate < n_customers * MIN_LEGIT_PER_ACCOUNT:
        raise GenerationError(
            "Each account needs at least "
            f"{MIN_LEGIT_PER_ACCOUNT} legitimate transactions before specials are added."
        )
    if 0 < n_fraud < len(TYPOLOGY_ORDER):
        raise GenerationError("Confirmed fraud count must cover every transactional typology.")


def _assign_roles(
    rng: np.random.Generator,
    account_ids: list[int],
    n_fraud: int,
    n_suspected: int,
    copies: int,
) -> dict[str, object]:
    order = rng.permutation(len(account_ids))
    shuffled = [account_ids[int(index)] for index in order]
    fraud = shuffled[:n_fraud]
    suspected = shuffled[n_fraud : n_fraud + n_suspected]
    overlap_ids = shuffled[
        n_fraud + n_suspected : n_fraud + n_suspected + len(OVERLAP_PATTERNS) * copies
    ]
    overlap: dict[int, str] = {}
    cursor = 0
    for pattern in OVERLAP_PATTERNS:
        for _ in range(copies):
            overlap[overlap_ids[cursor]] = pattern
            cursor += 1
    anchored = set(fraud) | set(suspected) | set(overlap)
    return {"fraud": fraud, "suspected": suspected, "overlap": overlap, "anchored": anchored}


def _legit_drafts(
    rng: np.random.Generator,
    world: World,
    behavior: CustomerBehavior,
    count: int,
    anchored: bool,
) -> list[dict[str, object]]:
    drafts: list[dict[str, object]] = []
    if anchored:
        for _ in range(4):
            drafts.append(_purchase(rng, world, behavior, protect=True))
    while len(drafts) < count:
        drafts.append(_sample_routine(rng, world, behavior))
    return drafts


def _assign_payroll(
    drafts_by_account: dict[int, list[dict[str, object]]],
    behaviors: dict[int, CustomerBehavior],
) -> None:
    """Place two payroll credits on every checking account.

    Indexes 0 and 1 stay clear of the tail slots later rewritten for overlap,
    coverage, and mule inflows. The credits use the account's payroll
    counterparty so the deposit is recurring rather than a one-off transfer.
    """
    for account_id, drafts in drafts_by_account.items():
        if len(drafts) < 2:
            raise GenerationError("Payroll placement needs two legitimate rows per account.")
        behavior = behaviors[account_id]
        for index in (0, 1):
            payroll = _ach(
                behavior,
                debit=False,
                amount=behavior.payroll_cents,
                counterparty_id=behavior.payroll_counterparty_id,
                device_id=behavior.enrolled_device_id,
            )
            payroll["timestamp"] = drafts[index]["timestamp"]
            payroll["protect"] = True
            drafts[index] = payroll


def _scenario_time(
    rng: np.random.Generator,
    drafts: list[dict[str, object]],
    low: int,
    high: int,
) -> datetime:
    """Pick a second inside the same window as legitimate activity.

    Scenario rows must not share one clock time, and that clock time must not
    sit outside the legitimate range. Either pattern would identify confirmed
    fraud from the timestamp alone.
    """
    used = {_epoch(_as_datetime(draft["timestamp"])) for draft in drafts}
    if high - low <= len(used):
        raise GenerationError("The simulation window cannot fit a scenario timestamp.")
    for _ in range(100):
        candidate = int(rng.integers(low, high))
        if candidate not in used:
            return _from_epoch(candidate)
    raise GenerationError("Could not place a scenario timestamp on this account.")


def _apply_coverage(
    world: World,
    drafts_by_account: dict[int, list[dict[str, object]]],
    fraud_accounts: list[int],
) -> None:
    """Rewrite legitimate rows so every fraud transaction type also occurs legitimately."""
    builders = {
        TYPE_WIRE_OUT: lambda behavior: _wire(
            world,
            behavior,
            incoming=False,
            amount=behavior.typical_debit_cents,
            counterparty_id=behavior.friend_counterparty_id,
            device_id=behavior.enrolled_device_id,
        ),
        TYPE_CNP: lambda behavior: _cnp(
            world,
            behavior,
            merchant_id=behavior.familiar_merchant_ids[0],
            device_id=None,
            amount=behavior.typical_debit_cents,
            city=behavior.home_city,
            state=behavior.home_state,
            region=behavior.home_region,
        ),
        TYPE_ATM_WITHDRAWAL: lambda behavior: _atm(
            world,
            behavior,
            deposit=False,
            amount=behavior.typical_debit_cents,
            city=behavior.home_city,
            state=behavior.home_state,
            region=behavior.home_region,
        ),
        TYPE_CHECK_DEPOSIT: lambda behavior: _mobile(
            world, behavior, amount=behavior.payroll_cents, device_id=behavior.enrolled_device_id
        ),
        TYPE_P2P_SENT: lambda behavior: _p2p(
            behavior,
            sent=True,
            amount=behavior.typical_debit_cents,
            counterparty_id=behavior.friend_counterparty_id,
            device_id=behavior.enrolled_device_id,
        ),
        TYPE_P2P_RECEIVED: lambda behavior: _p2p(
            behavior,
            sent=False,
            amount=behavior.typical_debit_cents,
            counterparty_id=behavior.friend_counterparty_id,
            device_id=behavior.enrolled_device_id,
        ),
        TYPE_ACH_DEBIT: lambda behavior: _ach(
            behavior,
            debit=True,
            amount=behavior.typical_debit_cents,
            counterparty_id=behavior.biller_counterparty_ids[0],
            device_id=behavior.enrolled_device_id,
        ),
        TYPE_WIRE_IN: lambda behavior: _wire(
            world,
            behavior,
            incoming=True,
            amount=behavior.typical_debit_cents,
            counterparty_id=behavior.friend_counterparty_id,
            device_id=behavior.enrolled_device_id,
        ),
        TYPE_ATM_DEPOSIT: lambda behavior: _atm(
            world,
            behavior,
            deposit=True,
            amount=behavior.typical_debit_cents,
            city=behavior.home_city,
            state=behavior.home_state,
            region=behavior.home_region,
        ),
    }
    if not fraud_accounts:
        return
    if len(fraud_accounts) < len(COVERAGE_TYPES):
        raise GenerationError(
            "Not enough fraud accounts to plant shared legitimate transaction types."
        )
    for account_id, transaction_type in zip(fraud_accounts, COVERAGE_TYPES, strict=False):
        drafts = drafts_by_account[account_id]
        stamp = drafts[-2]["timestamp"]
        replacement = builders[transaction_type](world.behaviors[account_id])
        replacement["timestamp"] = stamp
        replacement["protect"] = True
        drafts[-2] = replacement


def _apply_overlap(
    rng: np.random.Generator,
    world: World,
    drafts_by_account: dict[int, list[dict[str, object]]],
    overlap: dict[int, str],
) -> None:
    for account_id in sorted(overlap):
        behavior = world.behaviors[account_id]
        drafts = drafts_by_account[account_id]
        stamp = _as_datetime(drafts[-1]["timestamp"])
        pattern = overlap[account_id]
        if pattern == OVERLAP_TRAVEL:
            city, state, region = _other_location(rng, behavior.home_state)
            merchant_id = _merchant_in_state(
                world, state, exclude=set(behavior.familiar_merchant_ids)
            )
            merchant = world.merchant_by_id[merchant_id]
            edited = _purchase(
                rng,
                world,
                behavior,
                protect=True,
                amount=behavior.typical_debit_cents,
                merchant_id=merchant_id,
                city=str(merchant["city"]),
                state=str(merchant["state"]),
                region=str(merchant["region"]),
            )
            edited["location_city"] = city
            edited["location_state"] = state
            edited["location_region"] = region
            edited["location"] = f"{city}, {state}"
        elif pattern == OVERLAP_NEW_DEVICE:
            device_id = _new_customer_device(world, behavior, stamp - timedelta(days=1))
            edited = _purchase(rng, world, behavior, protect=True, device_id=device_id)
        elif pattern == OVERLAP_PROFILE_CHANGE:
            _add_event(
                world, behavior, EVENT_PHONE_CHANGE, stamp - timedelta(days=2), "mobile", None
            )
            edited = _purchase(rng, world, behavior, protect=True)
        elif pattern == OVERLAP_NEW_COUNTERPARTY:
            edited = _p2p(
                behavior,
                sent=True,
                amount=behavior.typical_debit_cents,
                counterparty_id=_other_person(world, behavior),
                device_id=behavior.enrolled_device_id,
            )
            edited["protect"] = True
        elif pattern == OVERLAP_HIGH_VALUE:
            edited = _purchase(
                rng,
                world,
                behavior,
                protect=True,
                amount=behavior.typical_debit_cents * 8,
            )
        else:
            raise GenerationError(f"Unknown overlap pattern '{pattern}'.")
        edited["timestamp"] = stamp
        drafts[-1] = edited


def _apply_suspicion_context(
    world: World,
    behavior: CustomerBehavior,
    drafts: list[dict[str, object]],
    suspicion: str,
) -> None:
    if suspicion != SUSPICION_MULE:
        return
    people = [_other_person(world, behavior), _other_person(world, behavior, salt=5)]
    amount = behavior.typical_debit_cents * 4
    for index, counterparty_id in zip((-4, -3), people, strict=True):
        stamp = drafts[index]["timestamp"]
        replacement = _p2p(
            behavior,
            sent=False,
            amount=amount,
            counterparty_id=counterparty_id,
            device_id=behavior.enrolled_device_id,
        )
        replacement["timestamp"] = stamp
        drafts[index] = replacement


def _fraud_draft(
    rng: np.random.Generator,
    world: World,
    behavior: CustomerBehavior,
    typology: str,
    guarantee: bool,
    stamp: datetime,
) -> dict[str, object]:
    """Build one confirmed-fraud transaction for a ground-truth scenario."""
    if typology == TYPOLOGY_ACCOUNT_TAKEOVER:
        device_id = _new_customer_device(world, behavior, stamp - timedelta(hours=3))
        _add_event(
            world, behavior, EVENT_PASSWORD_RESET, stamp - timedelta(hours=20), "online", None
        )
        city, state, region = (
            (behavior.home_city, behavior.home_state, behavior.home_region)
            if guarantee
            else _other_location(rng, behavior.home_state)
        )
        sent = guarantee or int(rng.integers(0, 2)) == 0
        draft = (
            _p2p(
                behavior,
                sent=True,
                amount=behavior.typical_debit_cents * 6,
                counterparty_id=_other_person(world, behavior),
                device_id=device_id,
                city=city,
                state=state,
                region=region,
            )
            if sent
            else _wire(
                world,
                behavior,
                incoming=False,
                amount=behavior.typical_debit_cents * 6,
                counterparty_id=_other_person(world, behavior),
                device_id=device_id,
                city=city,
                state=state,
                region=region,
            )
        )
    elif typology == TYPOLOGY_CNP:
        if guarantee:
            merchant_id = _merchant_in_state(
                world,
                behavior.home_state,
                exclude=set(behavior.familiar_merchant_ids),
            )
            draft = _cnp(
                world,
                behavior,
                merchant_id=merchant_id,
                device_id=behavior.enrolled_device_id,
                amount=behavior.typical_debit_cents,
                city=behavior.home_city,
                state=behavior.home_state,
                region=behavior.home_region,
            )
        else:
            city, state, region = _other_location(rng, behavior.home_state)
            merchant_id = _merchant_in_state(world, state, exclude=set())
            draft = _cnp(
                world,
                behavior,
                merchant_id=merchant_id,
                device_id=None,
                amount=behavior.typical_debit_cents * 6,
                city=city,
                state=state,
                region=region,
            )
    elif typology == TYPOLOGY_ATM:
        city, state, region = _other_location(rng, behavior.home_state)
        amount = int(rng.integers(2, 16)) * 2_000
        draft = _atm(
            world, behavior, deposit=False, amount=amount, city=city, state=state, region=region
        )
    elif typology == TYPOLOGY_ACH:
        counterparty_id = (
            behavior.biller_counterparty_ids[0]
            if guarantee
            else world.business_ids[behavior.customer_id % len(world.business_ids)]
        )
        draft = _ach(
            behavior,
            debit=True,
            amount=behavior.typical_debit_cents * 6,
            counterparty_id=counterparty_id,
            device_id=behavior.enrolled_device_id,
        )
    elif typology == TYPOLOGY_WIRE:
        device_id = _new_customer_device(world, behavior, stamp - timedelta(hours=3))
        if not guarantee:
            _add_event(
                world, behavior, EVENT_PASSWORD_RESET, stamp - timedelta(hours=20), "online", None
            )
        draft = _wire(
            world,
            behavior,
            incoming=False,
            amount=behavior.typical_debit_cents if guarantee else behavior.typical_debit_cents * 6,
            counterparty_id=_other_person(world, behavior),
            device_id=device_id,
        )
    elif typology == TYPOLOGY_ELDER:
        _add_event(world, behavior, EVENT_PHONE_CHANGE, stamp - timedelta(days=2), "mobile", None)
        draft = _wire(
            world,
            behavior,
            incoming=False,
            amount=behavior.typical_debit_cents * 6,
            counterparty_id=_other_person(world, behavior),
            device_id=behavior.enrolled_device_id,
        )
    elif typology == TYPOLOGY_MOBILE:
        device_id = _new_customer_device(world, behavior, stamp - timedelta(hours=3))
        amount = (
            behavior.payroll_cents if guarantee else max(behavior.typical_debit_cents * 2, 5_000)
        )
        draft = _mobile(world, behavior, amount=amount, device_id=device_id)
    else:
        raise GenerationError(f"Unsupported fraud typology '{typology}'.")
    draft["timestamp"] = stamp
    draft["label_role"] = LABEL_CONFIRMED
    draft["fraud_typology"] = typology
    draft["suspicion_type"] = SUSPICION_NONE
    draft["protect"] = guarantee
    return draft


def _suspected_draft(
    world: World,
    behavior: CustomerBehavior,
    drafts: list[dict[str, object]],
    suspicion: str,
    stamp: datetime,
) -> dict[str, object]:
    if suspicion == SUSPICION_MULE:
        inbound = int(drafts[-4]["amount_cents"]) + int(drafts[-3]["amount_cents"])
        draft = _wire(
            world,
            behavior,
            incoming=False,
            amount=inbound,
            counterparty_id=world.business_ids[behavior.customer_id % len(world.business_ids)],
            device_id=behavior.enrolled_device_id,
        )
    elif suspicion == SUSPICION_LAUNDERING:
        draft = _atm(
            world,
            behavior,
            deposit=True,
            amount=behavior.typical_debit_cents * 6,
            city=behavior.home_city,
            state=behavior.home_state,
            region=behavior.home_region,
        )
    elif suspicion == SUSPICION_OTHER:
        _add_event(world, behavior, EVENT_PHONE_CHANGE, stamp - timedelta(days=1), "mobile", None)
        draft = _p2p(
            behavior,
            sent=True,
            amount=behavior.typical_debit_cents * 2,
            counterparty_id=_other_person(world, behavior),
            device_id=behavior.enrolled_device_id,
        )
    else:
        raise GenerationError(f"Unsupported suspicion type '{suspicion}'.")
    draft["timestamp"] = stamp
    draft["label_role"] = LABEL_SUSPECTED
    draft["fraud_typology"] = None
    draft["suspicion_type"] = suspicion
    draft["protect"] = True
    return draft


def _force_shared_declines(drafts: list[dict[str, object]]) -> None:
    """Assign the same decline reasons to both classes so reason is not a label."""
    legit = [
        draft
        for draft in drafts
        if draft["label_role"] == LABEL_LEGITIMATE
        and draft["transaction_direction"] == DIRECTION_DEBIT
        and not draft["protect"]
    ]
    fraud = [
        draft
        for draft in drafts
        if draft["label_role"] == LABEL_CONFIRMED
        and draft["transaction_direction"] == DIRECTION_DEBIT
        and not draft["protect"]
    ]
    legit.sort(key=lambda draft: (int(draft["account_id"]), _as_datetime(draft["timestamp"])))
    fraud.sort(key=lambda draft: (int(draft["account_id"]), _as_datetime(draft["timestamp"])))
    if not fraud:
        if len(legit) < len(DECLINE_REASONS):
            raise GenerationError("Not enough unprotected debits to assign decline reasons.")
        for reason, draft in zip(DECLINE_REASONS, legit, strict=False):
            draft["requested_status"] = STATUS_DECLINED
            draft["decline_reason"] = reason
        return
    if len(legit) < len(DECLINE_REASONS) or len(fraud) < len(DECLINE_REASONS):
        raise GenerationError(
            "Not enough unprotected debits to share decline reasons across classes."
        )
    for reason, draft in zip(DECLINE_REASONS, legit, strict=False):
        draft["requested_status"] = STATUS_DECLINED
        draft["decline_reason"] = reason
    for reason, draft in zip(DECLINE_REASONS, fraud, strict=False):
        draft["requested_status"] = STATUS_DECLINED
        draft["decline_reason"] = reason


def _sample_routine(
    rng: np.random.Generator,
    world: World,
    behavior: CustomerBehavior,
) -> dict[str, object]:
    names = np.array(
        [
            "purchase",
            "ach_bill",
            "atm_withdrawal",
            "p2p_sent",
            "p2p_received",
            "mobile",
            "wire_in",
            "atm_deposit",
            "cnp",
        ]
    )
    weights = np.array([55, 12, 8, 6, 5, 5, 2, 3, 4], dtype=float)
    weights = weights / weights.sum()
    name = str(rng.choice(names, p=weights))
    amount = _vary(rng, behavior.typical_debit_cents)
    if name == "purchase":
        return _purchase(rng, world, behavior, protect=False, amount=amount)
    if name == "ach_bill":
        return _ach(
            behavior,
            debit=True,
            amount=amount,
            counterparty_id=behavior.biller_counterparty_ids[int(rng.integers(0, 2))],
            device_id=behavior.enrolled_device_id,
        )
    if name == "atm_withdrawal":
        return _atm(
            world,
            behavior,
            deposit=False,
            amount=int(rng.integers(2, 11)) * 2_000,
            city=behavior.home_city,
            state=behavior.home_state,
            region=behavior.home_region,
        )
    if name == "p2p_sent":
        return _p2p(
            behavior,
            sent=True,
            amount=amount,
            counterparty_id=behavior.friend_counterparty_id,
            device_id=behavior.enrolled_device_id,
        )
    if name == "p2p_received":
        return _p2p(
            behavior,
            sent=False,
            amount=amount,
            counterparty_id=behavior.friend_counterparty_id,
            device_id=behavior.enrolled_device_id,
        )
    if name == "mobile":
        return _mobile(
            world, behavior, amount=max(amount * 2, 500), device_id=behavior.enrolled_device_id
        )
    if name == "wire_in":
        return _wire(
            world,
            behavior,
            incoming=True,
            amount=amount,
            counterparty_id=behavior.friend_counterparty_id,
            device_id=behavior.enrolled_device_id,
        )
    if name == "atm_deposit":
        return _atm(
            world,
            behavior,
            deposit=True,
            amount=amount,
            city=behavior.home_city,
            state=behavior.home_state,
            region=behavior.home_region,
        )
    return _cnp(
        world,
        behavior,
        merchant_id=behavior.familiar_merchant_ids[0],
        device_id=behavior.enrolled_device_id,
        amount=amount,
        city=behavior.home_city,
        state=behavior.home_state,
        region=behavior.home_region,
    )


def _purchase(
    rng: np.random.Generator,
    world: World,
    behavior: CustomerBehavior,
    protect: bool,
    amount: int | None = None,
    merchant_id: int | None = None,
    device_id: int | None = None,
    city: str | None = None,
    state: str | None = None,
    region: str | None = None,
) -> dict[str, object]:
    if merchant_id is None:
        merchant_id = int(rng.choice(np.array(behavior.familiar_merchant_ids)))
    merchant = world.merchant_by_id[merchant_id]
    return _draft(
        behavior,
        amount_cents=behavior.typical_debit_cents if amount is None else amount,
        transaction_type=TYPE_PURCHASE,
        direction=DIRECTION_DEBIT,
        channel=CHANNEL_DEBIT_CARD,
        city=city or str(merchant["city"]),
        state=state or str(merchant["state"]),
        region=region or str(merchant["region"]),
        merchant_id=merchant_id,
        device_id=behavior.enrolled_device_id if device_id is None else device_id,
        protect=protect,
    )


def _cnp(
    world: World,
    behavior: CustomerBehavior,
    merchant_id: int,
    device_id: int | None,
    amount: int,
    city: str,
    state: str,
    region: str,
) -> dict[str, object]:
    del world
    return _draft(
        behavior,
        amount_cents=amount,
        transaction_type=TYPE_CNP,
        direction=DIRECTION_DEBIT,
        channel=CHANNEL_DEBIT_CARD,
        city=city,
        state=state,
        region=region,
        merchant_id=merchant_id,
        device_id=device_id,
    )


def _ach(
    behavior: CustomerBehavior,
    debit: bool,
    amount: int,
    counterparty_id: int,
    device_id: int | None,
) -> dict[str, object]:
    return _draft(
        behavior,
        amount_cents=amount,
        transaction_type=TYPE_ACH_DEBIT if debit else TYPE_ACH_CREDIT,
        direction=DIRECTION_DEBIT if debit else DIRECTION_CREDIT,
        channel=CHANNEL_ACH,
        city=behavior.home_city,
        state=behavior.home_state,
        region=behavior.home_region,
        counterparty_id=counterparty_id,
        device_id=device_id,
    )


def _wire(
    world: World,
    behavior: CustomerBehavior,
    incoming: bool,
    amount: int,
    counterparty_id: int,
    device_id: int | None,
    city: str | None = None,
    state: str | None = None,
    region: str | None = None,
) -> dict[str, object]:
    del world
    return _draft(
        behavior,
        amount_cents=amount,
        transaction_type=TYPE_WIRE_IN if incoming else TYPE_WIRE_OUT,
        direction=DIRECTION_CREDIT if incoming else DIRECTION_DEBIT,
        channel=CHANNEL_WIRE,
        city=city or behavior.home_city,
        state=state or behavior.home_state,
        region=region or behavior.home_region,
        counterparty_id=counterparty_id,
        device_id=device_id,
    )


def _atm(
    world: World,
    behavior: CustomerBehavior,
    deposit: bool,
    amount: int,
    city: str,
    state: str,
    region: str,
) -> dict[str, object]:
    device_id = world.atm_device_by_city[(city, state)]
    return _draft(
        behavior,
        amount_cents=amount,
        transaction_type=TYPE_ATM_DEPOSIT if deposit else TYPE_ATM_WITHDRAWAL,
        direction=DIRECTION_CREDIT if deposit else DIRECTION_DEBIT,
        channel=CHANNEL_ATM,
        city=city,
        state=state,
        region=region,
        device_id=device_id,
    )


def _p2p(
    behavior: CustomerBehavior,
    sent: bool,
    amount: int,
    counterparty_id: int,
    device_id: int | None,
    city: str | None = None,
    state: str | None = None,
    region: str | None = None,
) -> dict[str, object]:
    return _draft(
        behavior,
        amount_cents=amount,
        transaction_type=TYPE_P2P_SENT if sent else TYPE_P2P_RECEIVED,
        direction=DIRECTION_DEBIT if sent else DIRECTION_CREDIT,
        channel=CHANNEL_P2P,
        city=city or behavior.home_city,
        state=state or behavior.home_state,
        region=region or behavior.home_region,
        counterparty_id=counterparty_id,
        device_id=device_id,
    )


def _mobile(
    world: World,
    behavior: CustomerBehavior,
    amount: int,
    device_id: int | None,
) -> dict[str, object]:
    del world
    return _draft(
        behavior,
        amount_cents=amount,
        transaction_type=TYPE_CHECK_DEPOSIT,
        direction=DIRECTION_CREDIT,
        channel=CHANNEL_MOBILE_DEPOSIT,
        city=behavior.home_city,
        state=behavior.home_state,
        region=behavior.home_region,
        device_id=device_id,
    )


def _draft(
    behavior: CustomerBehavior,
    *,
    amount_cents: int,
    transaction_type: str,
    direction: str,
    channel: str,
    city: str,
    state: str,
    region: str,
    merchant_id: int | None = None,
    counterparty_id: int | None = None,
    device_id: int | None = None,
    protect: bool = False,
) -> dict[str, object]:
    if amount_cents <= 0:
        raise GenerationError("Transaction amounts must be positive integer cents.")
    return {
        "account_id": behavior.checking_account_id,
        "timestamp": None,
        "amount_cents": int(amount_cents),
        "currency": "USD",
        "transaction_type": transaction_type,
        "transaction_direction": direction,
        "merchant_id": merchant_id,
        "counterparty_id": counterparty_id,
        "device_id": device_id,
        "location": f"{city}, {state}",
        "location_city": city,
        "location_state": state,
        "location_region": region,
        "channel": channel,
        "requested_status": STATUS_POSTED,
        "decline_reason": None,
        "label_role": LABEL_LEGITIMATE,
        "fraud_typology": None,
        "suspicion_type": SUSPICION_NONE,
        "protect": protect,
    }


def _new_customer_device(world: World, behavior: CustomerBehavior, enrolled_at: datetime) -> int:
    device_id = world.next_device_id
    world.next_device_id += 1
    world.devices.append(
        {
            "device_id": device_id,
            "customer_id": behavior.customer_id,
            "device_type": "mobile_app",
            "os_family": "android",
            "fingerprint": f"sim-device-{device_id:06d}",
            "first_seen_at": enrolled_at,
            "enrolled_at": enrolled_at,
        }
    )
    _add_event(world, behavior, EVENT_DEVICE_BOUND, enrolled_at, "mobile", None)
    return device_id


def _add_event(
    world: World,
    behavior: CustomerBehavior,
    event_type: str,
    event_at: datetime,
    channel: str,
    counterparty_id: int | None,
) -> None:
    event_id = world.next_event_id
    world.next_event_id += 1
    world.events.append(
        {
            "event_id": event_id,
            "account_id": behavior.checking_account_id,
            "customer_id": behavior.customer_id,
            "counterparty_id": counterparty_id,
            "event_type": event_type,
            "event_at": event_at,
            "channel": channel,
            "details": json.dumps({"event_type": event_type}),
        }
    )


def _other_person(world: World, behavior: CustomerBehavior, salt: int = 3) -> int:
    pool = world.person_ids
    candidate = pool[(behavior.customer_id + salt) % len(pool)]
    if candidate == behavior.friend_counterparty_id:
        candidate = pool[(behavior.customer_id + salt + 1) % len(pool)]
    if candidate == behavior.friend_counterparty_id:
        raise GenerationError("Person counterparty pool is too small.")
    return candidate


def _merchant_in_state(world: World, state: str, exclude: set[int]) -> int:
    choices = [
        merchant_id
        for merchant_id in world.merchants_by_state.get(state, [])
        if merchant_id not in exclude
    ]
    if not choices:
        choices = [
            merchant_id for merchant_id in world.merchant_by_id if merchant_id not in exclude
        ]
    if not choices:
        raise GenerationError(f"No merchant available in {state}.")
    return choices[0]


def _other_location(rng: np.random.Generator, home_state: str) -> tuple[str, str, str]:
    choices = [location for location in LOCATIONS if location[1] != home_state]
    return choices[int(rng.integers(0, len(choices)))]


def _vary(rng: np.random.Generator, typical: int) -> int:
    multiplier = float(rng.lognormal(0.0, 0.15))
    multiplier = min(max(multiplier, 0.75), 1.35)
    return max(100, int(round(typical * multiplier)))


def _unique_times(rng: np.random.Generator, count: int, low: int, high: int) -> list[datetime]:
    """Draw distinct UTC seconds without materializing the whole window."""
    available = high - low
    if available < count:
        raise GenerationError("The routine window cannot fit unique transaction timestamps.")
    chosen: set[int] = set()
    while len(chosen) < count:
        chosen.add(int(rng.integers(low, high)))
    return [_from_epoch(value) for value in sorted(chosen)]


def _epoch(value: datetime) -> int:
    aware = value.replace(tzinfo=UTC)
    return int(aware.timestamp())


def _from_epoch(seconds: int) -> datetime:
    return datetime.fromtimestamp(seconds, tz=UTC).replace(tzinfo=None)


def _as_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    raise GenerationError(f"Expected a timestamp, received {value!r}.")


# Imported for overlap diagnostics callers that want the indicator list beside generation.
__all__ = ["BEHAVIORAL_INDICATORS", "TRANSACTION_COLUMNS", "build_activity", "overlap_copies"]
