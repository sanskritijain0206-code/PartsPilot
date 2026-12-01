import requests


def fetch_weather(city: str) -> dict:
    return requests.get(f"https://wttr.in/{city}?format=j1", timeout=10).json()
