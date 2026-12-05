from random import choice, sample
from pathlib import Path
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


async def get_town_coords(client: httpx.AsyncClient, town: str) -> tuple[float, float]:
    if town not in town_coords:
        response = await client.get(f'{GEOAPIFY_URL}/v1/geocode/search', params={
            'text': f'{GEOCODE_ALIASES.get(town, town)}, Singapore',
            'filter': 'countrycode:sg',
            'format': 'json',
            'limit': 1,
            'apiKey': os.environ['GEOAPIFY_API_KEY'],
        })
        response.raise_for_status()
        result = response.json()['results'][0]
        town_coords[town] = (result['lon'], result['lat'])
    return town_coords[town]


async def find_places(town: str, category: str) -> list[str]:
    async with httpx.AsyncClient(timeout=10) as client:
        lon, lat = await get_town_coords(client, town)
        response = await client.get(f'{GEOAPIFY_URL}/v2/places', params={
            'categories': CATEGORIES[category],
            'filter': f'circle:{lon},{lat},{SEARCH_RADIUS_M}',
            'limit': 50,
            'apiKey': os.environ['GEOAPIFY_API_KEY'],
        })
        response.raise_for_status()

    names = {feature['properties'].get('name') for feature in response.json()['features']}
    names.discard(None)  # Unnamed places aren't useful recommendations
    return list(names)


async def handle_response(text: str) -> str:
    processed: str = text.lower().strip()

    if 'hello' in processed:
        return 'Hey there! Enter a town you want to lepak and I\'ll recommend a spot!'

    if 'idk' in processed:
        return 'Just choose a town you\'re at right now or want to go and I\'ll recommend a spot!'

    words = processed.split()

    # Match the town first (towns can be more than one word); the rest is the category
    town = None
    category = None
    for i in range(len(words)):
        possible_town = ' '.join(words[:i+1])
        if possible_town in town_keys:
            town = possible_town
            category = ' '.join(words[i+1:])
            break

    if not town:
        return choice(['I don\'t think I know places for that town','Please try another town', 'I don\'t recognize that town. Please try again!',
                       'Not sure where that is.... you could check in /towns for the list of places I support!','Not sure about spots for that place.. maybe try something else?'])

    # A category the user asked for is tried alone; otherwise try them all in random order
    if category in CATEGORIES:
        to_try = [category]
    else:
        to_try = sample(list(CATEGORIES), len(CATEGORIES))

    try:
        for category in to_try:
            places = await find_places(town, category)
            if places:
                break
    except (httpx.HTTPError, KeyError, IndexError) as e:
        # Don't log str(e): httpx errors include the request URL, which contains the API key
        status = e.response.status_code if isinstance(e, httpx.HTTPStatusError) else ''
        print(f'Place lookup failed for {town} / {category}: {type(e).__name__} {status}')
        return 'Sorry, I couldn\'t look up places right now. Please try again in a bit!'

    if not places:
        what = category if len(to_try) == 1 else 'spots'
        return f'I couldn\'t find any {what} around {town.title()}. Try another category or town!'

    return choice(replies).format(choice(places))
