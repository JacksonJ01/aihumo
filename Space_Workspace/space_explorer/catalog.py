"""Archive registry. 'Catalog only' does not mean executable search adapter."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Archive:
    Name: str
    Coverage: str
    Endpoint: str
    Status: str
    Notes: str

ARCHIVES = [
    Archive('MAST', 'JWST, HST, TESS, Kepler/K2, GALEX and additional astronomy collections',
            'https://mast.stsci.edu/api/v0/index.html', 'Integrated',
            'Observation search, previews, product inventory, downloads, and positional comparisons.'),
    Archive('Earthdata CMR', 'Earth observing satellites: MODIS, Landsat-linked products, VIIRS and more',
            'https://cmr.earthdata.nasa.gov/search/site/docs/search/api.html', 'Catalog search',
            'Collection discovery only; granules may require Earthdata Login.'),
    Archive('NASA PDS', 'Mars rovers, planetary orbiters, asteroid and comet missions',
            'https://pds.nasa.gov/api/search/1/', 'Catalog search',
            'PDS registry keyword discovery; product formats and distribution vary by node.'),
    Archive('HEASARC', 'High-energy astronomy, Swift, Fermi, X-ray missions and legacy archives',
            'https://heasarc.gsfc.nasa.gov/docs/archive/apis.html', 'Documentation/link-out',
            'Specialized TAP/astroquery adapter not implemented; HEASARC warns released astroquery.skyview may be broken.'),
    Archive('IRSA', 'WISE, Spitzer, 2MASS, infrared catalogs and images',
            'https://irsa.ipac.caltech.edu/ibe/', 'Documentation/link-out',
            'SIA v2 and TAP service; integrated query deferred.'),
    Archive('JPL Horizons', 'Solar-system object ephemerides and orbital states',
            'https://ssd.jpl.nasa.gov/horizons/', 'Documentation/link-out',
            'Numerical ephemeris rather than image-observation archive.'),
    Archive('NASA Open APIs', 'APOD, Mars imagery, NeoWs and other public endpoints',
            'https://api.nasa.gov/', 'Documentation/link-out',
            'Separate API key and rate-limit rules, not one universal archive.'),
    Archive('SPDF CDAWeb', 'Heliophysics: magnetic fields, plasma, solar-wind/spacecraft time series',
            'https://cdaweb.gsfc.nasa.gov/WebServices/REST/', 'Documentation/link-out',
            'REST time-series data; would feed existing 2D/3D time-aware graphs.'),
    Archive('NASA Exoplanet Archive', 'Confirmed planets, candidate systems, host-star catalogs',
            'https://exoplanetarchive.ipac.caltech.edu/docs/TAP/usingTAP.html', 'Documentation/link-out',
            'Uses modern TAP service; catalogs rather than FITS image products.'),
    Archive('NASA TechPort', 'Active and completed technology research projects',
            'https://techport.nasa.gov/help', 'Documentation/link-out',
            'Project status and research scope; not an astronomical observation service.'),
    Archive('NASA Image Library', 'Public NASA photographs, video and audio assets',
            'https://images.nasa.gov/docs/images.nasa.gov_api_docs.pdf', 'Documentation/link-out',
            'Public media assets are distinct from raw instrument measurements.'),
    Archive('NASA Missions Directory', 'Active and past NASA missions',
            'https://www.nasa.gov/missions/', 'Official directory/link-out',
            'Use mission filters here; mission operational status differs from archive release date.'),
    Archive('SpaceX (community)', 'Historical launches, rockets, vehicles and pads',
            'https://github.com/r-spacex/SpaceX-API', 'Historical / unofficial',
            'Repository archived June 2026; not official current telemetry.'),
]

# Examples rather than a claim of exhaustive NASA mission coverage.
# Mission operations and archive availability must be treated as separate dimensions.
@dataclass(frozen=True)
class MissionInfo:
    Name: str
    Operations: str
    DataArchive: str
    SourceUrl: str
    Note: str = ''

MISSION_EXAMPLES = [
    MissionInfo('James Webb (JWST)', 'Operating', 'MAST',
                'https://science.nasa.gov/mission/webb/'),
    MissionInfo('Hubble (HST)', 'Operating', 'MAST',
                'https://science.nasa.gov/mission/hubble/'),
    MissionInfo('TESS', 'Operating / extended', 'MAST',
                'https://science.nasa.gov/mission/tess/'),
    MissionInfo('Kepler / K2', 'Ended 2018', 'MAST',
                'https://science.nasa.gov/mission/kepler/'),
    MissionInfo('GALEX', 'Ended 2013', 'MAST',
                'https://science.nasa.gov/resource/galex-galaxy-evolution-explorer/'),
    MissionInfo('Spitzer', 'Ended 2020', 'IRSA',
                'https://science.nasa.gov/mission/spitzer/'),
]

