from langchain_core.tools import tool

@tool
def clothing_tool(weather: str):
    """
    Recommend clothing based on weather.
    """

    weather = weather.lower()

    recommendations = []

    if "cold" in weather:
        recommendations.extend([
            "Heavy Jacket",
            "Gloves",
            "Beanie"
        ])

    if "rain" in weather:
        recommendations.extend([
            "Umbrella",
            "Waterproof Shoes"
        ])

    return recommendations