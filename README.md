# Gaoligong Vegetation Atlas

Coding coursework: published census records, image/text retrieval, an interactive interface, authored data notation, sonification and editable Blender versions. Prepared with AI coding assistance.

## Continue on this computer

1. Double-click `Open_Notebooks.command` to open the three notebooks in the project environment.
2. Start with `03_Rerun_the_Process.ipynb`. Change `PLOT_ID` and `LAYER`, run the cells and inspect the new drawing, sound and source hashes.
3. Double-click `Open_Vegetation_Website.command` to start the web app at http://127.0.0.1:8896 and request a Blender bridge. The public export omits private runtime settings; configure a local environment as described below.
4. In the web app choose **Run a process → Recompute drawing & sound**. The same Python function runs behind both interfaces. The output includes the actual run time and a new run ID.
5. Use **Check current connections** before the live Blender portion. It checks the current bridge separately from the old saved demonstrations. Keep Blender open. The original archive, section studio, live editing and version history remain available.

If port 8896 belongs to an older project, close that project's server and reopen this launcher. The launcher checks project identity instead of reusing the wrong server. Startup errors are in `.runtime/website.log` and `.runtime/blender.log`.

## On another computer

Create a Python 3.12 environment in this folder and install the recorded dependencies:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/launch_website.py
```

Blender is expected at `/Applications/Blender.app` on macOS; otherwise run `scripts/start_live_bridge.py` inside your installed Blender. The bridge uses a dynamically allocated loopback port and a private token stored under `.runtime/`.

The CLIP weights are not bundled. Put the previously downloaded `openai/clip-vit-base-patch32` files in `models/clip` or set `CLIP_MODEL_DIR`. Cached source embeddings are included; fresh semantic queries and registration of new images require the checkpoint. The local planner additionally requires a running Ollama with `qwen3:0.6b`. Census recomputation, botanical drawing and sound do not require either model or Blender.

## What was verified in this continuation

`scripts/verify_current.py` recalculates all 19 plots × 3 overlapping DBH strata, checks metrics against the earlier analysis, exercises request handlers without a socket, creates a fresh output through the job endpoint, and checks invalid inputs and private-file protection. See `results/current_verification.json`.

All three notebooks were re-executed cell by cell using IPython in-process execution; their visible outputs are real results. See `results/current_notebook_execution.json`. Saved Blender/agent demonstrations in notebook 02 are historical evidence. They do not prove that Blender or Ollama is currently connected.

On 5 December 2026 the updated web interface and running Blender were verified: generate, edit, capture and compare. The captured edit moved plot_GMT01_16 by +0.1 along Z (72 changed vertices; 168 unchanged), while census sources remained unchanged. See results/live_browser_verification.json. Ollama was not retested in this latest check.

## Data interpretation

There are 500 distinct image files from 279 observation records, 500 distinct taxon text records, and 19 published 2013 GMT01 census plots (1,498–3,204 m). Regional reference photos are not plot photographs. The overlapping DBH strata must not be added together.

Fresh processing uses recorded abundance and basal area to recompute relative abundance, relative dominance, RIV and Shannon diversity. Symbol dimensions and synthesized pitches are authored mappings, not real tree heights, botanical morphology or field recordings. Fresh outputs are placed under `derived/recomputed/`; they are not automatically re-embedded or registered as new searchable archive records.

BEST census: https://doi.org/10.6084/m9.figshare.30877097.v8 (CC BY 4.0). Taxon checklist: https://doi.org/10.15468/7xc4hy (CC0). Keep the individual photograph attributions and licences in `licenses/`.

## December 7 review

Prepare the student-made film (maximum 3 minutes), student-made PDF (maximum 10 pages), public GitHub scripts and publicly accessible OneDrive datasets. Put the two actual sharing links in the PDF. The film and PDF are separate from the one-minute IDW music video. The student confirmed later permission for AI assistance in the film and PDF. AI assistance is disclosed; the student records the narration.

The code export contains scripts, web source, notebooks and this README. The data export contains the source datasets, derived outputs, cached analysis and licences. Extract both into the same project folder to reconstruct the full project. The code is now public on GitHub and the complete data ZIP is available through OneDrive. Private runtime paths/tokens are omitted from those publication-preparation exports.

## Public submission links

- Code: https://github.com/huangzhongqi6789-hue/Gaoligong-Vegetation-Atlas
- All datasets, derived outputs and licences (ZIP download): https://liveuclac-my.sharepoint.com/:f:/g/personal/ucbvhq4_ucl_ac_uk/IgC7yNGlwsCyTY7rp-KEdNMWATJ9JNxwgTulFBSDB4ehhLw

Download the data ZIP from OneDrive, extract it, and place this repository's files inside the extracted `Gaoligong_Vegetation_Atlas` folder. The data folder and scripts folder must be siblings. The OneDrive link is anyone-view; anonymous access was checked on 5 December 2026.
