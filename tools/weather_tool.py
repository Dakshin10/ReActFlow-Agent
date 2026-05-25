from langchain.tools import tool

@tool
def weather_tool(location: str):
    """
    Get weather information for a location.
    """

    return f"""
Weather in {location}:

- Temperature: 5°C
- Condition: Cold and rainy
- Humidity: 70%
- Wind: Moderate
"""