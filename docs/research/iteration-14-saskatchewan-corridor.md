# Iteration 14 — Saskatchewan corridor source receipt

**Retrieved:** 2026-11-30 17:58 UTC  
**Area:** WGS84 bbox `-108.5,52,-107.5,53`  
**Use:** local product demonstration and geometry/import acceptance  
**Git status:** raw and normalized files are kept under Git-ignored `data/reference/downloads/saskatchewan-corridor/`; they are not bundled in the repository.

## Sources and terms

| Layer | Official source page | ArcGIS query layer | Publisher's license text | Publisher caveat |
|---|---|---|---|---|
| Saskatchewan pipelines | [Pipelines ItemInfo](https://gis.saskatchewan.ca/egis/rest/services/Economy/Pipelines_and_Flowlines/FeatureServer/0/iteminfo) | [FeatureServer/0/query](https://gis.saskatchewan.ca/egis/rest/services/Economy/Pipelines_and_Flowlines/FeatureServer/0/query) | Government of Saskatchewan Standard Unrestricted Use Data License (Version 2.0) | Publisher says locations are best-fit mapping representations, can be altered as information changes, and are not guaranteed accurate. |
| Saskatchewan reported petroleum incidents | [Incidents ItemInfo](https://gis.saskatchewan.ca/egis/rest/services/Economy/Petroleum/FeatureServer/21/iteminfo) | [FeatureServer/21/query](https://gis.saskatchewan.ca/egis/rest/services/Economy/Petroleum/FeatureServer/21/query) | Government of Saskatchewan Standard Unrestricted Use Data License (Version 2.0) | Attributes vary by incident version; null can mean not applicable. Pre-IRIS legacy incidents may be plotted at the legal-subdivision centroid from the report. |

The importer fetches each item page at run time and stops if the documented license phrase is absent. It labels the datasets `documented`, retains the terms text, and records the source URL. That label records the published source statement; it is not a separate legal opinion or a guarantee of source accuracy.

## Acquisition and row accounting

The importer asks each layer for intersecting object IDs, downloads complete ArcGIS JSON pages in batches, and converts Esri point/polyline geometry to WGS84 GeoJSON. It then checks the returned geometry against the requested AOI using an exact point-in-box / segment-rectangle intersection check. The exact filter is needed because this live source returned an ID candidate in each layer whose actual geometry was west of the selected area.

| Layer | Candidate IDs | Full rows returned | Excluded outside exact AOI | Accepted source keys | API rejected rows | Geometry |
|---|---:|---:|---:|---:|---:|---|
| Pipelines | 45 | 45 | 1 | 44 | 0 | 44 `LineString` |
| Reported incidents | 54 | 54 | 1 | 53 | 0 | 53 `Point` |
| **Total** | **99** | **99** | **2** | **97** | **0** | **44 lines, 53 points** |

Pipeline stable key fields are `LICENCENUMBER`, `SEGMENTIDENTIFIER`, and `SEGMENTNUMBER`. Incident stable key fields are `INCIDENTREFID` and `INCIDENTVERSION`. Every returned candidate had a non-empty unique composite key; no key was derived from geometry or from an API-generated row number.

## Snapshot manifest

Manifest: `data/reference/downloads/saskatchewan-corridor/manifest.json`. Raw ArcGIS pages are stored under `data/reference/downloads/saskatchewan-corridor/raw/`.

| Layer | Raw page SHA-256 | Normalized GeoJSON SHA-256 | Local import receipt | Dataset ID |
|---|---|---|---|---|
| Pipelines | `0b00c8c5879ee2444f862f70c39719c44d6df5cb10ecb4e8b07d1ce229c74c24` | `91b409d8404369a418b066b25bb5f15d78abf13653d04b9aa33fbd7dcf60ff20` | `46206104-d455-4fb1-b368-5a9ada603a4f` | `935809e2-1650-47d6-b2c8-c38adb005531` |
| Reported incidents | `913731efe1ad1245cd74c23d4a4c1e2a7ac3ce65df026910121f7efa2ee979f2` | `6eea44eeb8ba4a4a3d7f475830f51fa8fa780a7c23f9ec6a9de1ffca89c2fd8a` | `16fca255-fdaa-4af9-b996-5ac90939a7cc` | `bd175ba3-2761-4b4e-8bb8-4b7f763ceef5` |

The pipeline source includes `DATAEXTRACTTIMESTAMP` values from 2026-11-27 that vary by segment within the same layer; no single layer-wide `data_as_of` date is written. The incident response did not expose a comparable layer extract timestamp. The database records retrieval time separately. Original attributes, stable source keys, normalized geometry, source URL, terms label, rights state, and normalized-file SHA-256 are retained per imported record/dataset.

## Runtime behavior observed

- The local API and PostGIS were rebuilt with the generic point/line geometry schema while preserving the existing Compose database volume.
- Local health returned `status=ok`, `database=ok`.
- The exact AOI asset query returned 97 records: 44 `LINESTRING` and 53 `POINT`.
- Both the filtered GeoJSON export and CSV export contained 97 records; CSV geometry fields were populated. Each exported row retained documented rights and an official Saskatchewan source URL.
- The map displayed 97 records, showed the Saskatchewan pilot extent, and allowed opening both a pipeline detail and a legacy incident detail. The incident detail explicitly said that pre-IRIS legacy records may use a legal-subdivision centroid.
- The local app uses its own WGS84 SVG view and does not request external basemap tiles.

## Limits

- These records represent a small area, not statewide coverage. The publisher may revise the source and the manifest pins only this retrieved snapshot.
- The pipeline is a licensed best-fit map line, not a surveyed engineering alignment or a guarantee that the segment is active.
- Reported incidents are only the publisher's reported records. Version-specific nulls and centroid-based legacy locations can reduce interpretability and precision.
- This import does not associate incidents to individual pipeline assets, wells, parcels, permits, or ownership records. Proximity is not an established relationship.
- A successful import validates transport, normalization, geometry, and provenance handling; it does not prove user value, operational accuracy, or vendor parity.
