"""Data fetching: Reeds Rains listings + HM Land Registry sold prices."""

import json
import re
import time

import pandas as pd
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.reedsrains.co.uk"
LAND_REGISTRY_SPARQL = "https://landregistry.data.gov.uk/landregistry/query"

HEADERS = {
    "User-Agent": "PropertyFinderMVP/1.0 (personal research tool)",
    "Accept": "text/html,application/xhtml+xml",
}


def fetch_reeds_rains(max_price=None):
    """Scrape Reeds Rains Lambeth listings via JSON-LD structured data."""
    listings = []
    page = 1
    search_url = f"{BASE_URL}/properties-for-sale/lambeth-london"

    while True:
        url = search_url if page == 1 else f"{search_url}/!/page/{page}"
        resp = requests.get(url, headers=HEADERS, timeout=30)
        if resp.status_code != 200:
            break

        soup = BeautifulSoup(resp.text, "html.parser")
        links = _extract_property_links(soup)

        if not links:
            break

        for link in links:
            time.sleep(1)  # respect robots.txt crawl delay
            property_data = _scrape_property_page(link)
            if property_data:
                if max_price and property_data.get("price", 0) > max_price:
                    continue
                listings.append(property_data)

        page += 1
        time.sleep(1)

    if not listings:
        return pd.DataFrame()

    return pd.DataFrame(listings)


def _extract_property_links(soup):
    """Extract property detail page URLs from a search results page."""
    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/property/" in href and "-for-sale-" in href:
            full_url = href if href.startswith("http") else f"{BASE_URL}{href}"
            if full_url not in links:
                links.append(full_url)
    return links


def _scrape_property_page(url):
    """Fetch a property page and extract JSON-LD structured data."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        if resp.status_code != 200:
            return None

        soup = BeautifulSoup(resp.text, "html.parser")
        ld_scripts = soup.find_all("script", type="application/ld+json")

        for script in ld_scripts:
            try:
                data = json.loads(script.string)
                if _is_property_listing(data):
                    return _parse_json_ld(data, url)
            except (json.JSONDecodeError, TypeError):
                continue

        return None
    except requests.RequestException:
        return None


def _is_property_listing(data):
    """Check if JSON-LD data represents a property listing."""
    if isinstance(data, dict):
        types = data.get("@type", [])
        if isinstance(types, str):
            types = [types]
        return any(t in types for t in ["RealEstateListing", "Residence", "Accommodation", "Product"])
    return False


def _parse_json_ld(data, url):
    """Parse JSON-LD structured data into a flat dict."""
    address = data.get("address", {})
    geo = data.get("geo", {})
    offers = data.get("offers", data)  # price might be in offers or top-level

    price = _extract_price(offers) or _extract_price(data)

    return {
        "price": price,
        "address": address.get("streetAddress", ""),
        "postcode": address.get("postalCode", ""),
        "locality": address.get("addressLocality", ""),
        "beds": data.get("numberOfBedrooms") or data.get("numberOfRooms"),
        "baths": data.get("numberOfFullBathrooms") or data.get("numberOfBathroomsTotal"),
        "sqft": _extract_floor_area(data),
        "epc_rating": data.get("epcRating") or data.get("energyEfficiencyRating"),
        "tenure": data.get("tenure"),
        "lease_years": data.get("leaseYearsRemaining"),
        "service_charge": _extract_nested_price(data.get("serviceChargeAnnual")),
        "ground_rent": _extract_nested_price(data.get("groundRentAnnual")),
        "council_tax": data.get("councilTaxBand"),
        "lat": geo.get("latitude"),
        "lng": geo.get("longitude"),
        "description": data.get("description", "")[:500],
        "url": url,
        "ref": _extract_ref(url),
        "property_type": _extract_property_type(data),
    }


def _extract_price(data):
    """Extract numeric price from various JSON-LD formats."""
    if isinstance(data, dict):
        for key in ["price", "lowPrice", "highPrice"]:
            val = data.get(key)
            if val is not None:
                if isinstance(val, (int, float)):
                    return int(val)
                if isinstance(val, str):
                    cleaned = re.sub(r"[^\d]", "", val)
                    if cleaned:
                        return int(cleaned)
        # Check nested offers
        offers = data.get("offers")
        if isinstance(offers, dict):
            return _extract_price(offers)
    return None


def _extract_nested_price(data):
    """Extract price from nested {price, priceCurrency} dict."""
    if isinstance(data, dict):
        return data.get("price")
    if isinstance(data, (int, float)):
        return data
    return None


def _extract_floor_area(data):
    """Extract floor area, converting sqm to sqft if needed."""
    area = data.get("floorSize")
    if isinstance(area, dict):
        val = area.get("value")
        unit = area.get("unitCode", "").upper()
        if val and float(val) > 0:
            val = float(val)
            if unit in ("SQM", "MTK"):
                return round(val * 10.764)  # sqm to sqft
            return round(val)
    if isinstance(area, (int, float)):
        return round(area)
    return None


def _extract_ref(url):
    """Extract property reference from URL (e.g. 'kei250084' from '-id-kei250084')."""
    match = re.search(r"-id-(\w+)$", url)
    return match.group(1) if match else None


def _extract_property_type(data):
    """Extract property type from JSON-LD types."""
    types = data.get("@type", [])
    if isinstance(types, str):
        types = [types]

    type_map = {
        "Apartment": "flat",
        "House": "house",
        "SingleFamilyResidence": "house",
    }
    for t in types:
        if t in type_map:
            return type_map[t]

    # Fallback: check name/description
    name = (data.get("name") or "").lower()
    if "flat" in name or "apartment" in name:
        return "flat"
    if "house" in name or "terrace" in name:
        return "house"
    return "unknown"


def fetch_land_registry(postcodes, years_back=2):
    """Fetch sold prices from HM Land Registry via SPARQL.

    Args:
        postcodes: list of postcode prefixes (e.g. ["SE11", "SW8"])
        years_back: how many years of history to fetch
    """
    from datetime import datetime, timedelta

    cutoff = (datetime.now() - timedelta(days=years_back * 365)).strftime("%Y-%m-%d")

    # Build FILTER for postcodes
    postcode_filters = " || ".join(
        f'CONTAINS(UCASE(?postcode), "{pc.upper().strip()}")'
        for pc in postcodes
    )

    query = f"""
    PREFIX lrppi: <http://landregistry.data.gov.uk/def/ppi/>
    PREFIX lrcommon: <http://landregistry.data.gov.uk/def/common/>

    SELECT ?paon ?saon ?street ?town ?postcode ?amount ?date ?propertyType ?newBuild
    WHERE {{
        ?transx lrppi:pricePaid ?amount ;
                lrppi:transactionDate ?date ;
                lrppi:propertyAddress ?addr ;
                lrppi:propertyType ?propertyType .

        OPTIONAL {{ ?transx lrppi:newBuild ?newBuild }}

        ?addr lrcommon:paon ?paon ;
              lrcommon:street ?street ;
              lrcommon:town ?town ;
              lrcommon:postcode ?postcode .

        OPTIONAL {{ ?addr lrcommon:saon ?saon }}

        FILTER (?date >= "{cutoff}"^^xsd:date)
        FILTER ({postcode_filters})
    }}
    ORDER BY DESC(?date)
    LIMIT 1000
    """

    try:
        resp = requests.post(
            LAND_REGISTRY_SPARQL,
            data={"query": query},
            headers={"Accept": "application/sparql-results+json"},
            timeout=60,
        )
        resp.raise_for_status()
        results = resp.json()
    except requests.RequestException as e:
        print(f"Land Registry query failed: {e}")
        return pd.DataFrame()

    rows = []
    for binding in results.get("results", {}).get("bindings", []):
        saon = binding.get("saon", {}).get("value", "")
        paon = binding.get("paon", {}).get("value", "")
        street = binding.get("street", {}).get("value", "")
        address = f"{saon} {paon} {street}".strip()

        prop_type_uri = binding.get("propertyType", {}).get("value", "")
        prop_type = prop_type_uri.split("/")[-1].lower() if prop_type_uri else "unknown"

        rows.append({
            "address": address,
            "postcode": binding.get("postcode", {}).get("value", ""),
            "price": int(float(binding.get("amount", {}).get("value", 0))),
            "date": binding.get("date", {}).get("value", ""),
            "property_type": prop_type,
            "new_build": binding.get("newBuild", {}).get("value", "false") == "true",
        })

    return pd.DataFrame(rows)
