# Training experiment governance

Sentinel is a synthetic research and demonstration system. It is not a production-certified banking compliance system. An experiment measures a model on a synthetic book. It does not establish real-world detection performance, and it does not authorize an adverse account action.

## Synthetic data

Every training and evaluation row is simulated. Confirmed fraud, suspicious-only activity, and legitimate activity are separate labels. Suspicious-only rows are not treated as confirmed fraud and are not treated as legitimate in the binary matrix. They are counted and then excluded from supervised fitting and from binary metrics.

A prevalence target such as 2%, 5%, 10%, or 20% is an experimental configuration. It is not a recommendation for an operating point.

## Provenance

Each completed experiment records the dataset id, the database fingerprint, the generator version, and the source-code revision. The model artifact has its own fingerprint. The same request returns the stored experiment instead of fitting again.

Augmentation, when requested, is a prefix of the verified training-only pool of 1,750 distinct confirmed examples. Incidents are not copied to exceed that pool. Money-mule rows in that pool stay out of the binary matrix. Evaluation rows are not appended to training.

## Leakage

Model inputs are the existing point-in-time columns. Labels, contact fields, raw personal identifiers, and geographic proxy fields are rejected. The scaler and one-hot encoder are fit on the training matrix only. The amount-scaler mean is checked against the training mean before the experiment is stored.

The validation fold selects the threshold. The test fold is scored only when the user authorizes a final evaluation. Stress, drift, locked-test, and independent-holdout datasets cannot be training sources. Scoring one of those books uses the frozen model and the frozen threshold.

## Partitions

The stratified partition is the original Coursera design: 80% development and 20% test, with validation equal to 25% of development. The chronological partition is the future-transaction question. The customer-group partition holds out whole customers for a new-customer question. Those designs are not forced into one split.

An incident id cannot appear in two folds. An augmentation id cannot repeat a baseline incident.

## Bias, false positives, and drift

State and other geography fields are not model inputs because they can proxy for protected or socioeconomic attributes. A false positive is a legitimate synthetic transaction that would be queued for review. The workload panel turns that count into estimated review minutes. Those minutes are an assumption the user enters. They are not observed investigator time. Flagged transaction value is the sum of alerted amounts. It is not a realized loss and it is not recovered funds.

A stress or drift book can be scored to see whether recall moves. The current generator does not inject missing values, drift, or a custom channel mix. A dataset registered for those purposes is a separately generated book. The model is not refit to that book.

## Human oversight

Training starts only when the user validates the configuration and then starts training. Moving a control does not fit a model. Approval statuses are experimental, validated, approved for demo, rejected, and archived. Approval does not copy the artifact into `reports/model`. The operations console keeps the published model until a person replaces that published artifact outside this page. Rollback restores the previous demo-approved experiment in the experiment registry. It does not change the operations queue.

If a final test result influences a later configuration, the user records that fact. The later experiment is marked contaminated. A new independent holdout is required before that test is treated as clean. An independent synthetic holdout still does not establish real-world banking effectiveness.

## Unsupported uses

Do not use these models to decide that a person committed a crime. Do not use them to close, restrict, or refuse an account without a human decision. Do not describe Sentinel as a production BSA/AML system. Do not rank experiments that were measured on different datasets, partitions, or final-test authorizations.

There is no generative investigation assistant in this application. If one is added later, it has to stay separate from these statistical models, cite transaction or evidence identifiers, separate observed facts from model scores and from inferences, and refuse to invent evidence or to reach a criminal conclusion. Investigator notes and unresolved outcomes are not a fine-tuning set. A future instruction set would need its own reviewed provenance and its own evaluation.

## Reproducibility

The experiment id covers the dataset fingerprint, partition, model, seed, class weight, tree count, augmentation mode, and final-test flags. Review minutes are applied after scoring and do not change the id. A completed id is not overwritten.
