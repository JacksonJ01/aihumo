"""Official MAST Mashup API client. All network calls belong in a background worker."""
from __future__ import annotations
import datetime as dt
import json
import time
import requests
from .models import Observation, Product, Query, SearchPage, Number

MAST_INVOKE = 'https://mast.stsci.edu/api/v0/invoke'
MAST_DOWNLOAD = 'https://mast.stsci.edu/api/v0.1/Download/file'


def MjdNow() -> float:
    return dt.datetime.now(dt.timezone.utc).timestamp() / 86400 + 40587


def MjdDate(mjd: float | None) -> str:
    if mjd is None:
        return '—'
    try:
        return dt.datetime.fromtimestamp((float(mjd)-40587)*86400, dt.timezone.utc).strftime('%Y-%m-%d')
    except (ValueError, OverflowError, OSError):
        return '—'


class MastClient:
    def __init__(self, timeout: int = 45):
        self.Timeout = timeout

    def _Invoke(self, service: str, params: dict, page: int = 1, page_size: int = 100) -> dict:
        payload = {'service': service, 'params': params, 'format': 'json',
                   'page': page, 'pagesize': page_size, 'removenullcolumns': False}
        for attempt in range(5):
            response = requests.post(MAST_INVOKE, data={'request': json.dumps(payload)},
                                     headers={'User-Agent': 'CognitiveHub-SpaceExplorer/0.2'},
                                     timeout=self.Timeout)
            response.raise_for_status()
            data = response.json()
            status = str(data.get('status', '')).upper()
            if status == 'COMPLETE':
                return data
            if status not in ('EXECUTING', 'RUNNING'):
                raise RuntimeError(f"MAST status {status or 'UNKNOWN'}: {data.get('msg', '')}")
            if attempt < 4:
                time.sleep(1.5)
        raise TimeoutError('MAST query still processing; tighten your filters and try again')

    def Search(self, q: Query) -> SearchPage:
        filters = [{'paramName': 'dataRights', 'values': ['PUBLIC']},
                   {'paramName': 'intentType', 'values': ['science']}]
        if q.Mission and q.Mission != 'ALL':
            filters.append({'paramName': 'obs_collection', 'values': [q.Mission], 'separator': ';'})
        if q.Kind and q.Kind != 'ALL':
            filters.append({'paramName': 'dataproduct_type', 'values': [q.Kind.lower()]})
        if q.Instrument.strip():
            filters.append({'paramName': 'instrument_name', 'values': [],
                            'freeText': f"%{q.Instrument.strip()[:80]}%"})
        if q.Filter.strip():
            filters.append({'paramName': 'filters', 'values': [],
                            'freeText': f"%{q.Filter.strip()[:40]}%"})
        if q.Target.strip():
            filters.append({'paramName': 'target_name', 'values': [],
                            'freeText': f"%{q.Target.strip()[:80]}%"})
        if q.ReleasedWithinDays > 0:
            now = MjdNow()
            filters.append({'paramName': 't_obs_release',
                            'values': [{'min': now - q.ReleasedWithinDays, 'max': now + 1}]})
        params = {'columns': '*', 'filters': filters}
        service = 'Mast.Caom.Filtered'
        if q.Ra is not None and q.Dec is not None:
            if not (0 <= q.Ra < 360 and -90 <= q.Dec <= 90 and 0 < q.RadiusDeg <= 5):
                raise ValueError('RA 0–360, Dec −90–90, radius 0–5 degrees required.')
            params['position'] = f'{q.Ra}, {q.Dec}, {q.RadiusDeg}'
            service = 'Mast.Caom.Filtered.Position'
        result = self._Invoke(service, params, q.Page, q.PageSize)
        items = [self._Observation(row) for row in result.get('data', [])]
        # MAST v0 page requests do not document server-side sort. Sort *only the visible page*.
        items.sort(key=lambda i: i.ReleaseMjd if i.ReleaseMjd is not None else -1, reverse=True)
        paging = result.get('paging') or {}
        return SearchPage(items, q.Page, q.PageSize,
                          int(paging['rowsFiltered']) if paging.get('rowsFiltered') is not None else None,
                          'Newest release first within this retrieved page; browse other pages for more. '
                          'Release dates are not observation capture dates.')

    @staticmethod
    def _Observation(row: dict) -> Observation:
        obsid = str(row.get('obsid') or '')
        return Observation(Source='MAST', Identifier=obsid,
            Mission=str(row.get('obs_collection') or 'Unknown'),
            Target=str(row.get('target_name') or row.get('obs_title') or ''),
            Instrument=str(row.get('instrument_name') or ''),
            Waveband=str(row.get('wavelength_region') or ''),
            Filter=str(row.get('filters') or ''),
            Kind=str(row.get('dataproduct_type') or ''),
            ReleaseMjd=Number(row.get('t_obs_release')),
            ObservedMjd=Number(row.get('t_min')),
            Ra=Number(row.get('s_ra')),
            Dec=Number(row.get('s_dec')),
            Footprint=str(row.get('s_region') or ''),
            PreviewUrl=str(row.get('jpegURL') or ''),
            Public=str(row.get('dataRights') or 'PUBLIC').upper() == 'PUBLIC',
            ArchiveUrl='https://mast.stsci.edu/portal/Mashup/Clients/Mast/Portal.html',
            Extra={'obs_id': str(row.get('obs_id') or ''),
                   'proposal_id': str(row.get('proposal_id') or ''),
                   'em_min': Number(row.get('em_min')), 'em_max': Number(row.get('em_max')),
                   'exposure_s': Number(row.get('t_exptime'))})

    def Products(self, obsids: list[str], max_pages: int = 12) -> tuple[list[Product], bool]:
        if not obsids:
            return [], False
        products: list[Product] = []
        # Query each observation, so a very large exposure cannot starve other selections.
        truncated = False
        for obsid in obsids:
            if not str(obsid).isdigit():
                continue
            for page in range(1, max_pages + 1):
                raw = self._Invoke('Mast.Caom.Products', {'obsid': str(obsid)}, page, 500)
                for row in raw.get('data', []):
                    size = Number(row.get('size'))
                    try:
                        # MAST size metadata is bytes in the CAOM Products service.
                        byte_size = max(0, int(size)) if size is not None else None
                    except (ValueError, OverflowError):
                        byte_size = None
                    uri = str(row.get('dataURI') or '')
                    products.append(Product(Source='MAST', ObservationKey=f'MAST:{obsid}',
                        Identifier=uri or str(row.get('productFilename') or ''),
                        Filename=str(row.get('productFilename') or 'unknown'),
                        Size=byte_size, Kind=str(row.get('productType') or ''),
                        Subgroup=str(row.get('productSubGroupDescription') or ''),
                        Description=str(row.get('description') or ''), Url=uri,
                        Downloadable=bool(uri.startswith('mast:'))))
                info = raw.get('paging') or {}
                count = int(info.get('pagesFiltered') or 0)
                if count and page >= count:
                    break
                if len(raw.get('data', [])) < 500:
                    break
                if page == max_pages:
                    truncated = True
        unique = {p.Key: p for p in products if p.Identifier}
        return list(unique.values()), truncated

