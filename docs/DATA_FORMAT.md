# Input files

## Matrix: CSV or XLSX

The simplest layout has one row per sample, numeric feature columns, and a binary target:

```csv
sample,Group,F001,F002,F003
S001,Control,1.2,3.4,5.0
S002,Case,2.3,4.5,6.1
```

This two-row snippet only illustrates the schema. Upload at least four samples and two features; actual training needs enough members of each class for the chosen holdout and CV folds. The synthetic example has 80 samples. Sample and feature IDs must be unique. Set Target field and Sample ID field to your column names. Do not include unrelated numeric identifiers as predictors.

For unlabeled exploration, leave the target field empty. For new-sample prediction, upload the required feature columns with sample IDs; labels are not required and one sample is supported. Feature IDs must match the trained model.

## Optional annotations

```csv
feature,annotation,compound_id
F001,Example compound A,DEMO_C001
F002,Example compound B,DEMO_C002
```

Use identifiers from the same namespace as your pathway sets. `mz` is optional. This release does not resolve arbitrary compound names against an online database.

## Optional sample metadata

Use the same sample ID column as the matrix; metadata can supply labels and patient/group IDs. Select the group field when repeated samples from the same person must stay in one split.

## Pathway definitions and background

Upload a CSV with `pathway,compound_id`, one member per row. Background CSV uses one `compound_id` column. Use all measured, mapped compounds as the experimental background, not only selected features. Without it, the library background is used and the result is exploratory. The files in `example/` use fictional compounds and sets, not biological reference pathways.
