"""One HTTP request per subset: DAP4 constraint answered as a netCDF-4 file.

Opening a granule with netCDF-C over OPeNDAP costs several authenticated round
trips per file (about 4-6 s per granule, measured on 2026-12-14), and the
server sometimes fails half-way under load. Asking Hyrax directly for the
subset (``<granule>.dap.nc4?dap4.ce=<constraint>``) through one persistent
Earthdata session takes under 1 s and transfers only the window. The session
is opened once per process with the credentials of ``~/.netrc`` (earthaccess).
"""

from __future__ import annotations

from urllib.parse import quote

import numpy as np

_SESSION = None


def session():
    """Authenticated ``requests`` session of this process (created once)."""
    global _SESSION
    if _SESSION is None:
        import earthaccess

        earthaccess.login(strategy="netrc")
        _SESSION = earthaccess.get_requests_https_session()
    return _SESSION


def fetch_subset(url: str, constraint: str, timeout: float = 120.0) -> bytes:
    """Bytes of the netCDF-4 answer to a DAP4 constraint (OSError if refused)."""
    https = url.replace("dap4://", "https://", 1)
    r = session().get(f"{https}.dap.nc4?dap4.ce={quote(constraint, safe='/')}",
                      timeout=timeout)
    if r.status_code != 200:
        raise OSError(f"HTTP {r.status_code} for {https[-70:]}: {r.text[:200]}")
    return r.content


def read_subset(url: str, constraint: str, variable: str, coords: list[str]):
    """(values as float32 with NaN for missing, {coordinate: values})."""
    import netCDF4

    content = fetch_subset(url, constraint)
    with netCDF4.Dataset("subset", memory=content) as nc:
        group = nc["Grid"] if "Grid" in nc.groups else nc
        values = np.ma.filled(group[variable][:].astype(np.float32), np.nan)
        out = {c: np.asarray(group[c][:], dtype=np.float64) for c in coords}
    return values, out
