# Omics Workbench

Omics Workbench runs locally in a browser. It takes a CSV or Excel feature matrix as input and supports PCA, feature selection and binary classification.

[中文安装说明](README.zh-CN.md) · [Input formats](docs/DATA_FORMAT.md) · [Release notes](CHANGELOG.md)

## Supplementary data

| File | Contents |
| --- | --- |
| [Supplementary Data 1 – Complete feature list](supplementary/Supplementary_Data_1_Complete_Feature_List.xlsx) | Abundances for 10,036 features across 280 samples. The second row gives the group labels (218 PTC, 62 NC). |
| [Supplementary Data 2 – Mass-to-charge ratio and retention time](supplementary/Supplementary_Data_2_Correlation_between_Mass-to-Charge_Ratio_and_Retention_Time.xlsx) | Median m/z and retention time for 24,681 features. |

To open the matrix, select **Supplementary Data 1**, set **Matrix layout** to **Features in rows** and leave **Target field** as `Group`.

To look up a feature, match its ID in column A of Data 1 to `feature_id` in Data 2. Each of the 10,036 IDs has one match. Use `mzmed` for m/z and `rtmed_min` for retention time in minutes.

## Run locally

[Download the ZIP](https://github.com/QuarYwuu/omics-workbench/archive/refs/heads/main.zip) and extract it, or clone the repository.

```sh
git clone https://github.com/QuarYwuu/omics-workbench.git
cd omics-workbench
```

| System | Start command |
| --- | --- |
| Windows 10 or 11 (64-bit) | Double-click `start.bat` |
| Linux | `bash start.sh` |
| macOS | Install OpenMP once with `brew install libomp`, then run `bash start.sh` |

The first launch needs an internet connection to set up [uv](https://docs.astral.sh/uv/getting-started/installation/), Python 3.11 and the packages listed in `uv.lock`. Subsequent launches reuse `.venv`.

The browser opens at `http://127.0.0.1:8767` by default. If the port is busy, use the address printed in the terminal. Keep the terminal open during analysis and press **Ctrl+C** to stop the server.

## Analysis

**Load example dataset** opens a separate [simulated dataset](example/) with 80 samples and 30 features. For your own data, start with a processed abundance matrix. Each upload request can contain up to 250 MB.

The workbench compares elastic net, linear SVM, logistic regression, random forest and XGBoost on repeated splits. If a participant contributed several samples, use **Split by group / patient** to keep them together.

A panel selected using the full dataset can give optimistic performance estimates. To evaluate feature selection along with the classifier, run ANOVA or the genetic algorithm within each training fold.

Projects, models and figures are saved in `workspace/`. Set `OMICS_WORKSPACE` to change the location. Run one instance per workspace and stop active jobs before making a backup.

## Tests

```sh
uv run --locked python -m unittest discover -s tests -v
```

[Validation notes](docs/VALIDATION.md) · [GitHub Actions](https://github.com/QuarYwuu/omics-workbench/actions)
