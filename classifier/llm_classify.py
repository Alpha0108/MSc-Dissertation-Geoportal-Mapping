"""
LLM classification arm of the three-way comparison.

The LLM receives the ACTUAL DATA (columns + sample rows for tables; geometry
type, CRS, sample coordinates and attributes for GIS), not the metadata record.
It applies the SAME four-bucket rubric as the manual and deterministic judges,
and is blind to both of their calls. It returns structured JSON.

Model: set below. Record the exact string and run date in the AI-use log.
"""
import os, json, time
from dotenv import load_dotenv
from google import genai

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# Develop on flash-lite (500/day). Switch to "gemini-3.5-flash" for the final run.
LLM_MODEL = "gemini-3.5-flash-lite"

# The rubric given to the LLM. Identical wording to the manual/deterministic rubric,
# so disagreements reflect judgment on the data, not different definitions.
RUBRIC = """You are classifying whether a dataset's DATA can be placed on a map.
You are given the ACTUAL DATA CONTENT (columns and sample rows, or geometry
information), not a metadata description. Judge only from the data shown.

Classify into exactly ONE of these four buckets:

- "Direct": the data carries coordinates or geometry itself. This includes
  latitude/longitude columns, easting/northing or UTM columns, an OS National
  Grid Reference (alphanumeric like SP6419046470), or native geometry
  (points, lines, polygons). No external lookup needed to get a location.

- "Indirect": no coordinates, but the data carries a location HANDLE that
  needs a lookup or join to become a location: a postcode, an area/statistical
  code (e.g. an ONS/GSS code, a Canadian FSA), or a place/administrative name
  (town, ward, park name, prose directions).

- "Not at all": the data contains no location handle of any kind.

- "Unavailable": use ONLY if the data content shown is empty, corrupt, or is
  clearly not the dataset (e.g. an error page). If real data is shown, do not
  use this bucket.

Respond with ONLY a JSON object, no other text, in exactly this form:
{"class": "<one of: Direct | Indirect | Not at all | Unavailable>",
 "reasoning": "<one or two sentences citing the specific columns or values that decided it>",
 "location_handle": "<the column name(s) or value type that carries location, or null>"}
"""


def make_data_payload(kind, obj, max_rows=30, max_chars=6000):
    """Turn the already-fetched data into a compact text payload for the LLM.
    kind: 'table' -> obj is a pandas DataFrame; 'gis' -> obj is a GeoDataFrame."""
    if kind == "table":
        cols = list(obj.columns)
        sample = obj.head(max_rows).to_csv(index=False)
        text = f"TABLE DATA\nColumns: {cols}\nFirst {min(max_rows, len(obj))} rows (CSV):\n{sample}"
    elif kind == "gis":
        geom_types = sorted(set(obj.geometry.geom_type.dropna())) if len(obj) else []
        cols = [c for c in obj.columns if c != "geometry"]
        # a couple of sample coordinates so the LLM sees real geometry, not just a label
        sample_coords = []
        for g in obj.geometry.dropna().head(3):
            try:
                sample_coords.append(str(g.representative_point().coords[0]))
            except Exception:
                pass
        text = (f"GIS DATA\nGeometry types: {geom_types}\nFeature count: {len(obj)}\n"
                f"CRS: {obj.crs}\nAttribute columns: {cols}\n"
                f"Sample representative coordinates: {sample_coords}")
    else:
        text = "NO PARSEABLE DATA WAS RETRIEVED."
    return text[:max_chars]


def llm_classify(kind, obj):
    """Send the data to the LLM, return (class, reasoning, handle, raw)."""
    payload = make_data_payload(kind, obj)
    prompt = RUBRIC + "\n\nDATA:\n" + payload
    try:
        resp = _client.models.generate_content(model=LLM_MODEL, contents=prompt)
        raw = resp.text.strip()
        # strip code fences if the model wraps the JSON
        cleaned = raw.replace("```json", "").replace("```", "").strip()
        data = json.loads(cleaned)
        return data.get("class", "PARSE_ERROR"), data.get("reasoning", ""), data.get("location_handle"), raw
    except json.JSONDecodeError:
        return "PARSE_ERROR", "LLM did not return valid JSON", None, raw
    except Exception as e:
        return "API_ERROR", f"{type(e).__name__}: {e}", None, ""


if __name__ == "__main__":
    # tiny self-test with a fake table, no network needed for make_data_payload
    import pandas as pd
    df = pd.DataFrame({"NAME": ["A", "B"], "LATITUDE": [51.5, 52.1], "LONGITUDE": [-0.1, -1.2]})
    print(make_data_payload("table", df))
    print("---")
    print("Now calling the LLM on it:")
    print(llm_classify("table", df))