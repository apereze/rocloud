"""Find how GPM IMERG Final V07 half-hourly granules are served (for RPB, V8).

Searches the granule of 2010-06-24 18:00 UTC with earthaccess (credentials in
~/.netrc), prints its links, opens the OPeNDAP link with xarray (DAP2 and
DAP4) and prints variables, dimensions and the coordinates of the grid, so the
reader of ``rocloud.imerg`` can be written against the real service.

Example (repository root, environment ``rocloud``):
    python scripts/inspect_imerg.py > outputs/diagnostics/imerg_service.txt
"""

from __future__ import annotations

import earthaccess
import xarray as xr


def try_open(url: str) -> None:
    dap4 = "dap4://" + url.split("://", 1)[1]
    for label, candidate in (("as given", url), ("dap4", dap4)):
        try:
            with xr.open_dataset(candidate, engine="netcdf4") as ds:
                print(f"\nOPENED ({label}): {candidate}")
                print(ds)
                for name in ds.data_vars:
                    if "precip" in name.lower():
                        v = ds[name]
                        print(f"\n{name}: dims={v.dims} shape={v.shape}")
                        print(f"  attrs={dict(v.attrs)}")
                for c in ("lat", "lon", "time"):
                    if c in ds:
                        x = ds[c].values
                        print(f"{c}: {x[:3]} ... {x[-3:]} (n={x.size})")
                return
        except Exception as exc:  # report and try the next form
            print(f"\nfailed ({label}): {candidate}\n  {type(exc).__name__}: {exc}")


def main():
    earthaccess.login(strategy="netrc")
    results = earthaccess.search_data(short_name="GPM_3IMERGHH", version="07",
                                      temporal=("2010-06-24T18:00:00",
                                                "2010-06-24T18:29:59"))
    print(f"granules found: {len(results)}")
    for granule in results[:1]:
        print("\ncollection:", granule["meta"].get("collection-concept-id"))
        print("native id:", granule["meta"].get("native-id"))
        urls = [u.get("URL") for u in granule["umm"].get("RelatedUrls", [])]
        for u in urls:
            print("  url:", u)
        opendap = [u for u in urls if u and "opendap" in u.lower()]
        for u in opendap[:2]:
            try_open(u)


if __name__ == "__main__":
    main()
