from geopy.geocoders import Nominatim

from langchain_core.tools import tool

# ---------------------------------------------------
# GEOLOCATOR
# ---------------------------------------------------

geolocator = Nominatim(

    user_agent="reactflow-agent"
)

# ---------------------------------------------------
# MAP TOOL
# ---------------------------------------------------

@tool
def maps_tool(

    place: str
):

    """
    Get location coordinates using OpenStreetMap.
    """

    try:

        location = geolocator.geocode(

            place
        )

        if not location:

            return "Location not found."

        return {

            "place": place,

            "latitude": location.latitude,

            "longitude": location.longitude,

            "address": location.address
        }

    except Exception as e:

        return str(e)