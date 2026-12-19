# From the public BDGD (ANEEL) to "poles with registered customers"

The paper's cadastral zone was first built from a table of poles with
customers that the utility prepared from its BDGD. This note shows how to
rebuild the same table from the public BDGD alone, and how close the rebuilt
table is to the utility's. The rule was found by reverse engineering, and no
record of the utility's table is reproduced here. Code:
`scripts/01_poles_with_customers.py` (`cadastral_shadows.poles`).

## Source

- BDGD (Base de Dados Geográfica da Distribuidora) of CEMIG-D (ANEEL code
  4950), reference date 2023-12-31, version V11 of 2025-03-15. It is on the
  ANEEL open data portal as ArcGIS item `52904205104349d19142c5892ec50844`:
  <https://www.arcgis.com/sharing/rest/content/items/52904205104349d19142c5892ec50844/data>.
- The file is a zipped File Geodatabase of 4,491,692,855 bytes, SHA-256
  `cb0c409f668a332d02a60376ca136ca38a4b7f39928611817c5e5a542fe159ba`, in
  EPSG:4674. It is read straight from the zip.
- Licence: Open Data Commons Open Database License (ODbL), as stated on the
  dataset page of the ANEEL open data portal (checked 19 Dec 2026):
  <https://dadosabertos.aneel.gov.br/dataset/base-de-dados-geografica-da-distribuidora-bdgd>.
  Attribute the source ("Contains BDGD data, ANEEL, licensed under the ODbL").
  If you redistribute a derived database, such as the poles table written by
  `scripts/01`, release it under the ODbL as well. This repository ships no
  BDGD-derived database, only code (MIT) and aggregate results.
- The BDGD is regulated by PRODIST Module 10, "Sistema de Informação
  Geográfica Regulatório" (Annex X of ANEEL Normative Resolution 956/2021, in
  force since 1 Jan 2022):
  <https://www.gov.br/aneel/pt-br/centrais-de-conteudos/procedimentos-regulatorios/prodist>.
  Module 10 itself refers the data model, the entity list and the field coding
  to the *Manual de Instruções da BDGD* (items 15, 17 and 20.1), listed at
  <https://www.gov.br/aneel/pt-br/centrais-de-conteudos/manuais-modelos-e-instrucoes/distribuicao>.

## Layers and fields

| Layer | Fields used | Meaning (checked against the BDGD Manual, Revision 5, in force from 1 Mar 2026) |
|---|---|---|
| `PONNOT` (notable points: poles, structures) | `COD_ID`, `TIP_PN`, `ARE_LOC`, geometry | point id; point type; location area (`UB` urban, `NU` non-urban, as classified by the utility for continuity limits, not the census definition) |
| `UCBT_tab` (low-voltage consumer units) | `COD_ID`, `PN_CON`, `CTMT` | unit id; notable point the unit is associated with, usually the service-drop pole (= `PONNOT.COD_ID`); MV circuit (feeder) |
| `UCMT_tab` (medium-voltage consumer units) | `COD_ID`, `PN_CON`, `CTMT` | as above |
| `ARAT` (service area) | geometry | study area, used in `scripts/02` |

High-voltage units (`UCAT_tab`) are not used.

Sources in the Manual: Annex I (data model; `PONNOT` item 2.8, consumer
units items 2.2 to 2.4) and Annex II (data dictionary; domains `TPONNOT` 2.1
and `TARE` 2.2). The study uses the 2023 BDGD; the fields above and their
domains are the same in the 2026 Manual.

## Rule

1. Link consumer units to poles with `PN_CON = PONNOT.COD_ID`.
2. Count each consumer unit once (distinct `COD_ID`). The consumer tables
   repeat some units in more than one row: in the 2023 V11 file there are
   11.64 million LV rows for 10.74 million distinct units.
3. Count units of any status, active or inactive.
4. Keep a pole when it has at least one LV or MV unit.
5. A pole's feeder is the most frequent `CTMT` among its LV units, or among
   its MV units when it has none. Ties go to the smallest code.

## Fidelity against the utility's table

| Item | Agreement |
|---|---|
| Poles with customers | 2,417,283 rebuilt vs 2,417,290; 7 urban poles (1 unit each) only in the utility's table; none only in the rebuilt one |
| Coordinates, `ARE_LOC`, MV unit count | 100% |
| LV + MV unit count per pole | 99.999% |
| Feeder (`CTMT`) | 99.96%; all disagreements are poles whose units are on more than one feeder |
| Substations | the same 384, hence the same calibration/validation split |
| State-wide shadow map at 10 m | identical (0 cells differ; IoU 1.0) |
| Validation (validation half) | same captures at 1, 5 and 10%; AUC of the NTL ranking 0.7114 vs 0.7115; Spearman ρ 0.0376 vs 0.0379 |

The 7 extra poles probably come from an earlier release of the same 2023 BDGD
used by the utility. The feeder differences come from an unknown tie-breaking
rule. Neither changes the map.

## Other years

BDGD files of other years have the same layers. Point `paths.bdgd` to the
other geodatabase and run `scripts/01`. Check field names against the
version of the BDGD Manual for that year.
