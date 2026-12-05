from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from random import choice, sample
import json
import os

import httpx

BASE_DIR = Path(__file__).parent
GEOAPIFY_URL = 'https://api.geoapify.com'
SEARCH_RADIUS_M = 2000

# Bot category -> Geoapify Places categories
CATEGORIES = {
    'parks': 'leisure.park',
    'malls': 'commercial.shopping_mall',
    'food': 'catering.cafe,catering.restaurant,catering.food_court',
}

# Errors that mean "Geoapify couldn't answer right now"
LOOKUP_ERRORS = (httpx.HTTPError, KeyError, IndexError)

with open(BASE_DIR / 'towns.json', 'r', encoding='utf-8') as file:
    towns: list[str] = json.load(file)

with open(BASE_DIR / 'replies.json', 'r', encoding='utf-8') as file:
    replies: list[str] = json.load(file)

town_keys = {town.lower() for town in towns}

# Towns the geocoder doesn't recognise by name, mapped to a name it does
GEOCODE_ALIASES = {
    'central area': 'Downtown Core',
}

# Town coordinates never change, so each town is geocoded once per run
town_coords: dict[str, tuple[float, float]] = {}


def parse_request(text: str) -> tuple[str | None, str | None]:
    """Split e.g. 'ang mo kio food' into ('ang mo kio', 'food'). Unknown parts become None."""
    words = text.lower().split()
    for i in range(len(words)):
        possible_town = ' '.join(words[:i+1])
        if possible_town in town_keys:
            rest = ' '.join(words[i+1:])
            return possible_town, (rest if rest in CATEGORIES else None)
    return None, None


# An origin is where to search around, compact enough for Telegram button data:
#   't:<town>'        a town name, e.g. 't:bugis'
#   'l:<lat>,<lon>'   a shared location
def town_origin(town: str) -> str:
    return f't:{town}'


def location_origin(lat: float, lon: float) -> str:
    return f'l:{lat:.5f},{lon:.5f}'


def describe_origin(origin: str) -> str:
    kind, value = origin.split(':', 1)
    return value.title() if kind == 't' else 'you'


async def geoapify(path: str, **params) -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(f'{GEOAPIFY_URL}{path}',
                                    params={**params, 'apiKey': os.environ['GEOAPIFY_API_KEY']})
        response.raise_for_status()
        return response.json()


async def origin_coords(origin: str) -> tuple[float, float]:
    kind, value = origin.split(':', 1)
    if kind == 'l':
        lat, lon = value.split(',')
        return float(lat), float(lon)

    if value not in town_coords:
        data = await geoapify('/v1/geocode/search', text=f'{GEOCODE_ALIASES.get(value, value)}, Singapore',
                              filter='countrycode:sg', format='json', limit=1)
        result = data['results'][0]
        town_coords[value] = (result['lat'], result['lon'])
    return town_coords[value]


async def find_places(lat: float, lon: float, category: str) -> list[dict]:
    data = await geoapify('/v2/places', categories=CATEGORIES[category],
                          filter=f'circle:{lon},{lat},{SEARCH_RADIUS_M}',
                          bias=f'proximity:{lon},{lat}',  # Nearest first, so busy areas don't give far-off picks
                          limit=50)
    places = {}
    for feature in data['features']:
        name = feature['properties'].get('name')
        if name:  # Unnamed places aren't useful recommendations
            place_lon, place_lat = feature['geometry']['coordinates']
            places[name] = {'name': name, 'lat': place_lat, 'lon': place_lon}
    return list(places.values())


async def search(origin: str, category: str) -> tuple[str, list[dict]]:
    """Find places around an origin. A category not in CATEGORIES (e.g. 'surprise') tries
    them all in random order and settles on the first with results."""
    lat, lon = await origin_coords(origin)
    to_try = [category] if category in CATEGORIES else sample(list(CATEGORIES), len(CATEGORIES))
    for tried in to_try:
        places = await find_places(lat, lon, tried)
        if places:
            return tried, places
    return category, []


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * asin(sqrt(a))


def format_suggestion(place: dict, origin: str) -> str:
    text = choice(replies).format(place['name'])
    if origin.startswith('l:'):  # Distance only means something from where the user actually is
        meters = distance_m(*(float(n) for n in origin[2:].split(',')), place['lat'], place['lon'])
        away = f'{round(meters, -1):.0f} m' if meters < 1000 else f'{meters / 1000:.1f} km'
        text += f'\n📍 {away} away'
    return text


def maps_url(place: dict) -> str:
    return f'https://www.google.com/maps/search/?api=1&query={place["lat"]},{place["lon"]}'
