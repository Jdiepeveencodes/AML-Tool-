"""Controlled vocabularies for the fictional banking book.

City and state names are real US places used so later maps are coherent.
Street addresses, names, account numbers, and institutions are synthetic.
"""

from __future__ import annotations

Location = tuple[str, str, str]

LOCATIONS: tuple[Location, ...] = (
    ("Seattle", "WA", "West"),
    ("Portland", "OR", "West"),
    ("Phoenix", "AZ", "West"),
    ("Denver", "CO", "West"),
    ("Boise", "ID", "West"),
    ("Minneapolis", "MN", "Midwest"),
    ("Chicago", "IL", "Midwest"),
    ("Detroit", "MI", "Midwest"),
    ("Columbus", "OH", "Midwest"),
    ("Kansas City", "MO", "Midwest"),
    ("Austin", "TX", "South"),
    ("Dallas", "TX", "South"),
    ("Atlanta", "GA", "South"),
    ("Miami", "FL", "South"),
    ("Charlotte", "NC", "South"),
    ("Nashville", "TN", "South"),
    ("Boston", "MA", "Northeast"),
    ("New York", "NY", "Northeast"),
    ("Philadelphia", "PA", "Northeast"),
    ("Pittsburgh", "PA", "Northeast"),
)

MERCHANT_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("grocery", "5411"),
    ("fuel", "5541"),
    ("restaurant", "5812"),
    ("pharmacy", "5912"),
    ("electronics", "5732"),
    ("department_store", "5311"),
    ("travel", "4511"),
    ("home_improvement", "5200"),
)

FICTIONAL_INSTITUTIONS: tuple[str, ...] = (
    "Northwind Clearing",
    "Harborlight Payments",
    "Redcedar Transfer",
    "Lakeshore Settlement",
    "Brightline Custodian",
)

SEGMENTS: tuple[str, ...] = ("mass_market", "affluent", "student", "small_business")

# Everyday debit size and payroll size, in cents. Openings are large enough
# that assigned declines, not insolvency, determine transaction status.
SEGMENT_TYPICAL_DEBIT_CENTS: dict[str, int] = {
    "mass_market": 3_200,
    "affluent": 8_500,
    "student": 1_600,
    "small_business": 12_000,
}
SEGMENT_PAYROLL_CENTS: dict[str, int] = {
    "mass_market": 285_000,
    "affluent": 760_000,
    "student": 95_000,
    "small_business": 640_000,
}
SEGMENT_OPENING_CENTS: dict[str, int] = {
    "mass_market": 3_000_000,
    "affluent": 8_000_000,
    "student": 2_000_000,
    "small_business": 6_000_000,
}

CHANNEL_DEBIT_CARD = "debit_card"
CHANNEL_ACH = "ach"
CHANNEL_WIRE = "wire"
CHANNEL_ATM = "atm"
CHANNEL_P2P = "p2p"
CHANNEL_MOBILE_DEPOSIT = "mobile_check_deposit"
CHANNELS: tuple[str, ...] = (
    CHANNEL_DEBIT_CARD,
    CHANNEL_ACH,
    CHANNEL_WIRE,
    CHANNEL_ATM,
    CHANNEL_P2P,
    CHANNEL_MOBILE_DEPOSIT,
)

TYPE_PURCHASE = "purchase"
TYPE_CNP = "card_not_present_purchase"
TYPE_ACH_DEBIT = "ach_debit"
TYPE_ACH_CREDIT = "ach_credit"
TYPE_WIRE_OUT = "wire_out"
TYPE_WIRE_IN = "wire_in"
TYPE_ATM_WITHDRAWAL = "atm_withdrawal"
TYPE_ATM_DEPOSIT = "atm_deposit"
TYPE_P2P_SENT = "p2p_sent"
TYPE_P2P_RECEIVED = "p2p_received"
TYPE_CHECK_DEPOSIT = "check_deposit"

DIRECTION_DEBIT = "debit"
DIRECTION_CREDIT = "credit"
STATUS_POSTED = "posted"
STATUS_DECLINED = "declined"

DECLINE_REASONS: tuple[str, ...] = (
    "invalid_pin",
    "customer_canceled",
    "monitoring_hold",
)

LABEL_LEGITIMATE = "legitimate"
LABEL_CONFIRMED = "confirmed_fraud"
LABEL_SUSPECTED = "suspected_activity"
SUSPICION_NONE = "none"
SUSPICION_MULE = "suspected_money_mule"
SUSPICION_LAUNDERING = "suspected_money_laundering"
SUSPICION_OTHER = "other_suspicious"

TYPOLOGY_ACCOUNT_TAKEOVER = "account_takeover"
TYPOLOGY_CNP = "card_not_present"
TYPOLOGY_ATM = "atm_fraud"
TYPOLOGY_ACH = "ach_fraud"
TYPOLOGY_WIRE = "wire_transfer_fraud"
TYPOLOGY_ELDER = "elder_financial_exploitation"
TYPOLOGY_MOBILE = "mobile_deposit_fraud"

TYPOLOGY_ORDER: tuple[str, ...] = (
    TYPOLOGY_ACCOUNT_TAKEOVER,
    TYPOLOGY_CNP,
    TYPOLOGY_ATM,
    TYPOLOGY_ACH,
    TYPOLOGY_WIRE,
    TYPOLOGY_ELDER,
    TYPOLOGY_MOBILE,
)

# Baseline mix sums to 500. The allocator scales this mix for other sizes.
TYPOLOGY_WEIGHTS: dict[str, int] = {
    TYPOLOGY_ACCOUNT_TAKEOVER: 80,
    TYPOLOGY_CNP: 120,
    TYPOLOGY_ATM: 60,
    TYPOLOGY_ACH: 80,
    TYPOLOGY_WIRE: 50,
    TYPOLOGY_ELDER: 60,
    TYPOLOGY_MOBILE: 50,
}

SUSPICION_ORDER: tuple[str, ...] = (
    SUSPICION_MULE,
    SUSPICION_LAUNDERING,
    SUSPICION_OTHER,
)
SUSPICION_WEIGHTS: dict[str, int] = {
    SUSPICION_MULE: 50,
    SUSPICION_LAUNDERING: 30,
    SUSPICION_OTHER: 20,
}

EVENT_PAYEE_ON_FILE = "payee_on_file"
EVENT_PHONE_CHANGE = "phone_change"
EVENT_PASSWORD_RESET = "password_reset"
EVENT_EMAIL_CHANGE = "email_change"
EVENT_ADDRESS_CHANGE = "address_change"
EVENT_DEVICE_BOUND = "device_bound"
PROFILE_CHANGE_TYPES: frozenset[str] = frozenset(
    {
        EVENT_PHONE_CHANGE,
        EVENT_PASSWORD_RESET,
        EVENT_EMAIL_CHANGE,
        EVENT_ADDRESS_CHANGE,
    }
)

LABEL_SOURCE_BASELINE = "baseline_simulation"
EMAIL_DOMAIN = "sentinel-community.test"
MIN_LEGIT_PER_ACCOUNT = 8
FAMILIAR_DEVICE_DAYS = 7
AMOUNT_DEVIATION_MULTIPLIER = 3
MIN_PRIOR_DEBITS = 3

OVERLAP_TRAVEL = "travel"
OVERLAP_NEW_DEVICE = "new_device"
OVERLAP_PROFILE_CHANGE = "profile_change"
OVERLAP_NEW_COUNTERPARTY = "new_counterparty"
OVERLAP_HIGH_VALUE = "high_value"
OVERLAP_PATTERNS: tuple[str, ...] = (
    OVERLAP_TRAVEL,
    OVERLAP_NEW_DEVICE,
    OVERLAP_PROFILE_CHANGE,
    OVERLAP_NEW_COUNTERPARTY,
    OVERLAP_HIGH_VALUE,
)

INDICATOR_UNFAMILIAR_DEVICE = "unfamiliar_device"
INDICATOR_GEOGRAPHY = "geographic_inconsistency"
INDICATOR_AMOUNT = "amount_deviation"
INDICATOR_PROFILE = "recent_profile_change"
INDICATOR_COUNTERPARTY = "new_counterparty"
BEHAVIORAL_INDICATORS: tuple[str, ...] = (
    INDICATOR_UNFAMILIAR_DEVICE,
    INDICATOR_GEOGRAPHY,
    INDICATOR_AMOUNT,
    INDICATOR_PROFILE,
    INDICATOR_COUNTERPARTY,
)

REASON_UNFAMILIAR_DEVICE = "unfamiliar_device"
REASON_AMOUNT_DEVIATION = "amount_deviation"
REASON_UNUSUAL_FREQUENCY = "unusual_frequency"
REASON_UNFAMILIAR_COUNTERPARTY = "unfamiliar_counterparty"
REASON_GEOGRAPHY = "geographic_inconsistency"
REASON_PROFILE_CHANGE = "recent_profile_change"
REASON_AMOUNT_TO_BALANCE = "amount_relative_to_balance"
REASON_CODES: tuple[str, ...] = (
    REASON_UNFAMILIAR_DEVICE,
    REASON_AMOUNT_DEVIATION,
    REASON_UNUSUAL_FREQUENCY,
    REASON_UNFAMILIAR_COUNTERPARTY,
    REASON_GEOGRAPHY,
    REASON_PROFILE_CHANGE,
    REASON_AMOUNT_TO_BALANCE,
)
REASON_OBSERVABLE = "observable_evidence"
REASON_MODEL = "model_contribution"
REASON_SOURCES: tuple[str, ...] = (REASON_OBSERVABLE, REASON_MODEL)
SCORE_CLASSIFIER = "classifier_score"
SCORE_ANOMALY = "anomaly_score"
SCORE_OPERATIONAL = "operational_risk_score"
SCORE_KINDS: tuple[str, ...] = (SCORE_CLASSIFIER, SCORE_ANOMALY, SCORE_OPERATIONAL)
FREQUENCY_REASON_MIN_COUNT = 5
BALANCE_REASON_MIN_BASIS_POINTS = 5_000
