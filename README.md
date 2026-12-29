# Across the Channel

A static website comparing the UK and euro area economies. GitHub Actions fetches the figures once a day and GitHub Pages hosts the site. There are no API keys, servers or packages to install.

## Set up

1. On GitHub, create a new **public** repository. Leave it empty and keep the default branch name `main`.
2. In the repository, open **Settings > Pages** and set **Source** to **GitHub Actions**. Do this before uploading.
3. Unzip the project. On the repository page choose **uploading an existing file**, drag in everything *inside* the `uk-euro-economy` folder and commit.
4. Check that `.github/workflows/update.yml` is in the repository. Folders starting with a dot are hidden on many computers (on a Mac, press Cmd+Shift+. to show them). If it is missing, choose **Add file > Create new file**, type `.github/workflows/update.yml` as the name and paste in the contents.
5. Open **Actions**. A run should have started. If not, choose **Update data and publish site > Run workflow**.
6. When it finishes, the site is at `https://YOUR-USERNAME.github.io/REPOSITORY-NAME/`.

If saving the figures fails with a permissions error, open **Settings > Actions > General** and choose **Read and write permissions**.

## If a run has a red cross

Open the run and look at **Report any sources that failed**. The site still publishes, and any failed series keeps its last good figures.

## Change what is shown

Edit the `INDICATORS` list in `scripts/fetch_data.py`. Copy an existing entry and change the series code:

| Source | Helper | Where to find codes |
|---|---|---|
| ONS | `ons("/path/timeseries/code/dataset", "months")` | The address of any time series page on ons.gov.uk |
| Bank of England | `boe("CODE")` | bankofengland.co.uk/boeapps/database |
| ECB | `ecb("FLOW", "KEY")` | data.ecb.europa.eu |
| Eurostat | `eurostat("dataset", geo="EA", ...)` | ec.europa.eu/eurostat/databrowser |

Series ids set the line colour: `uk`, `ea` or `fx`, defined in `site/style.css`.

## Run it on your own computer

    python3 scripts/fetch_data.py
    python3 -m http.server --directory site

Then open http://localhost:8000. To run the tests: `python3 -m unittest discover tests`

## Good to know

- GitHub pauses scheduled workflows in public repositories after 60 days without activity. If that happens, re-enable the workflow under **Actions**.
- Check each provider's terms before using the site commercially, particularly the Bank of England's.
