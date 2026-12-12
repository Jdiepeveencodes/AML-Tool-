# LinkedIn announcements

**Do not post.** These drafts stay in the repository until the developer copies one and publishes it. No LinkedIn API call was made. No public URL is included, because the repository is private and the temporary demonstration tunnel is stopped. Add a link only after publication of the repository is approved.

## Draft A — project note

SENTINEL is a financial-crime investigation console for a fictional community bank.

I built a synthetic book of 100,000 transactions and a queue on top of it. The selected model is a random forest trained after augmentation. On a 20,000-row test fold it raises 93 alerts. Validation F1 is 0.94. The threshold was chosen on the validation fold, not the test fold.

The console keeps observable evidence separate from model contribution. Geography is an investigator reason, not a model input. Opening a case does not file a suspicious-activity report or restrict an account.

This is an educational simulation. The metrics are not live-bank performance.

Tagline: Detect. Investigate. Explain.

## Draft B — technical note

A fraud-model accuracy number can be the class mix. On this book, 500 of 100,000 transactions are confirmed fraud, so a model that alerts on nothing is about 99.5 percent accurate and catches nothing.

The queue I shipped is the random forest with the best validation F1 after augmentation: 0.94, threshold 0.4394, 93 test alerts, test F1 0.91. Five of those alerts are false positives. Twelve confirmed-fraud rows are missed. Scores are uncalibrated.

Amounts are integer cents. Labels sit in their own table. Suspected activity is not treated as proved fraud.

Synthetic data. Not a production AML system.

## Draft C — short post

Shipped an investigation console for a fictional bank: 100,000 synthetic transactions, a measured random-forest queue (93 alerts, validation F1 0.94), and a case workflow that does not file a SAR.

Detect. Investigate. Explain.

The figures are from the simulation, not a live portfolio.
