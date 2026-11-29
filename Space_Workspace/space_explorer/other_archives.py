"""Read-only metadata discovery from NASA CMR and PDS. Not a data download interface."""
import requests
from .models import Observation, Query, SearchPage

class CmrClient:
    def Search(self, q: Query) -> SearchPage:
        params = {'page_size': max(1, min(q.PageSize, 100)), 'page_num': q.Page}
        if q.Target.strip():
            params['keyword'] = q.Target.strip()[:100]
        if q.Mission not in ('ALL', ''):
            params['platform'] = q.Mission
        r = requests.get('https://cmr.earthdata.nasa.gov/search/collections.json',
                         params=params, timeout=45,
                         headers={'User-Agent': 'CognitiveHub-SpaceExplorer/0.2'})
        r.raise_for_status()
        raw = r.json().get('feed', {})
        obs = []
        for e in raw.get('entry', []):
            urls = e.get('links', [])
            valid = next((link['href'] for link in urls if link.get('href', '').startswith('https://')
                          and not link.get('inherited')), '')
            obs.append(Observation(Source='CMR', Identifier=str(e.get('id', '')),
                Mission=str(e.get('short_name') or ''), Target=str(e.get('title') or ''),
                Kind='Earth collection', Public=True, ArchiveUrl=valid or
                'https://search.earthdata.nasa.gov/',
                Extra={'summary': str(e.get('summary') or '')[:2000],
                       'updated': str(e.get('updated') or '')}))
        return SearchPage(obs, q.Page, q.PageSize, None,
            'Earthdata collection metadata only; granules and credentials handled at source.')


class PdsClient:
    def Search(self, q: Query) -> SearchPage:
        # PDS Search API's `keywords` is free text. It does not expose page numbers;
        # v1 app intentionally returns first page, without faking deeper pagination.
        if q.Page != 1:
            return SearchPage([], q.Page, q.PageSize, None,
                              'PDS keyword catalog currently supports first page only.')
        params = {'limit': max(1, min(q.PageSize, 100)), 'keywords': q.Target.strip()[:100]}
        r = requests.get('https://pds.nasa.gov/api/search/1/products',
                         params=params, timeout=45, headers={'Accept': 'application/json',
                         'User-Agent': 'CognitiveHub-SpaceExplorer/0.2'})
        r.raise_for_status()
        data = r.json()
        entries = data.get('data', [])
        obs = []
        for e in entries:
            prop = e.get('properties') or {}
            def first(*names):
                for key in names:
                    value = prop.get(key)
                    if isinstance(value, list) and value:
                        return str(value[0])
                    if isinstance(value, str) and value:
                        return value
                return ''
            identifier = str(e.get('id') or first('lidvid', 'pds:Identification_Area.pds:logical_identifier'))
            title = first('pds:Identification_Area.pds:title', 'title') or identifier
            obs.append(Observation(Source='PDS', Identifier=identifier,
                Mission='PDS', Target=title, Kind=first('product_class') or 'Planetary record',
                ArchiveUrl='https://pds.nasa.gov/', Extra={'description': title}))
        return SearchPage(obs, 1, q.PageSize, None,
            'PDS registry results are metadata only; coverage depends on registered nodes.')

