# Legacy code (frozen)

Files copied byte for byte (Windows CRLF line endings included) from the original
working folders on 2026-12-07. Do not edit, format or lint them; `.gitattributes`
marks this folder `-text` so git never converts line endings, and
`tests/test_regression_data.py` checks the SHA-256 sums in `SHA256SUMS`.

| File | Original path | Role |
|---|---|---|
| `ROCLoud_V2.3.py` | `MAESTRIAtres/python_programs/ROCLoud_V2.3.py` | ROCLOUD 2.3 (2 March 2022); produced `MAESTRIAtres/800/NA` and `800/EP`, 2000-2020 |
| `rocloud_extension_2025.ipynb` | `1_ROCLOUD_Extensión/rocloud.ipynb` | notebook that produced `NA_PA_ROC` and `EP_PA_ROC`, 2021-2024; outputs kept as a record of the run |
| `rocloud_extension_2025.py` | `1_ROCLOUD_Extensión/rocloud.py` | script version of the extension; **not** what produced `*_PA_ROC` |
| `Separar_textos.py` | `MAESTRIAtres/python_programs/Separar_textos.py` | splits `NATL_/NEPAC_TCSize_2000-2020.dat` into one file per storm (input of 2.3) |
| `RORB.py` | `MAESTRIAtres/python_programs/RORB.py` | radius of the precipitation band (RPB) with IMERG V06B |

Differences between the three ROCLOUD versions, all verified by diff:

- `rocloud_extension_2025.py` vs `ROCLoud_V2.3.py`: image path `E:/IR` instead of
  `D:/IR`; `save_df` reads with `sep=','` instead of `sep='\n'` (pandas ≥ 2); basin
  and file name fixed in the script instead of `input()`.
- `rocloud_extension_2025.ipynb` vs `rocloud_extension_2025.py`: in
  `calculo_radios` the notebook skips fixes north of **30°N** (`ctpp[1] <= 30`), the
  script and 2.3 north of 35°N; the notebook writes the internal table directly
  (16 columns, comma separated, no `MWS`) and wraps each storm in a bare
  `try/except` that skips failures silently.

Original repository of the 2.x code: https://github.com/apereze/MAESTRIAtres
