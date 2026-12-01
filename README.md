# SARANSHI — Multilingual Text-to-Knowledge Graph

A browser-based NLP demo that turns text pasted by a user into entity nodes and evidence-linked relationship edges. The graph is regenerated from the current text so old input does not remain mixed into a new graph.

## Launch in 2 steps (Windows)

1. Double-click **`run.bat`** (first launch creates a virtual environment and installs requirements; then it starts the server and opens the browser).
2. If the browser does not open, go to **http://127.0.0.1:8000**.

Keep the command window open while presenting. Stop the server with `Ctrl+C`.

## Ready-to-use judge demo paragraph

Click **Load demo text** in the web page or paste:

> Microsoft was founded by Bill Gates and Paul Allen in 1975. Microsoft is headquartered in Redmond, Washington. Bill Gates lives in Seattle. India is a country in South Asia. New Delhi is the capital of India. ISRO is located in Bengaluru.

Then click **Extract graph**. Use Fit graph / Re-layout controls, click an edge to show its evidence, switch to NER Studio and Graph analytics, then export JSON or CSV.

## Features

- Paste text in English, Bengali, Hindi and mixed text; TXT upload.
- Entity recognition: Person, Organization, Location, Date and generic Entity labels.
- Rule-based relation extraction with source sentence evidence and confidence indicator.
- Low-confidence co-occurrence shown as `MENTIONED_WITH` (dashed grey edge) rather than presented as a factual relationship.
- Interactive graph: fit-to-view, re-layout, toggle relation labels, click nodes and edges to inspect details.
- Graph and triple table are replaced when new text is processed; dataset import supports multi-row accumulation.
- NER Studio: text highlighting and entity frequency table.
- Graph analytics, manual triple review, exact-match evaluation workspace.
- CSV and JSON graph export.
- CSV / JSON / JSONL / TXT dataset import and preview; import multiple rows into one graph.

## India-focused dataset/model resources

- **AIKosh / IndiaAI datasets platform:** https://aikosh.indiaai.gov.in/home
- **AI4Bharat Naamapadam dataset (NER for 11 Indic languages):** https://huggingface.co/datasets/ai4bharat/naamapadam
- **AI4Bharat IndicNER model:** https://huggingface.co/ai4bharat/IndicNER (model repository access is gated; follow its access requirements)
- **Indic NLP resource catalog:** https://github.com/AI4Bharat/indicnlp_catalog

The app links to these resources and can import text datasets supplied by the user. **It does not download, train on, or claim to be trained on Naamapadam/AIKosh data in its default configuration.** The default extraction is a transparent rule/heuristic fallback. Dataset licensing and model access conditions must be checked before use.

### Optional IndicNER model setup

This is optional. It may require Hugging Face access approval and login for `ai4bharat/IndicNER`.

1. Install optional packages:
   ```powershell
   pip install -r requirements-optional-ner.txt
   ```
2. After obtaining model access, sign in to Hugging Face CLI and provide your token when prompted:
   ```powershell
   hf auth login
   ```
3. Set the model variable in the same PowerShell terminal before starting the server:
   ```powershell
   $env:SARANSH_NER_MODEL="ai4bharat/IndicNER"
   uvicorn main:app --reload
   ```

If access is not granted or optional packages are absent, the app continues with its fallback extractor.

## Notes on accuracy

- The fallback uses gazetteers, name-patterns, date-patterns and relation-trigger rules. It is a demonstration baseline, not a state-of-the-art multilingual model.
- Relation rules require a trigger in the sentence. When no typed relation is found, the closest entity pair may be connected with a low-confidence `MENTIONED_WITH` association; verify it using the evidence sentence.
- Arbitrary text is accepted, but recognition accuracy is not guaranteed for every language, script, domain, or name.
- For a judge demo, test the chosen input before presenting.

## Manual run

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open http://127.0.0.1:8000
