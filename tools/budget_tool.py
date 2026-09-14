from langchain_core.tools import tool

@tool
def budget_tool(days: int):
    """
    Estimate travel budget.
    """

    hotel = days * 80
    food = days * 25
    transport = days * 15

    total = hotel + food + transport

    return {

        "hotel": hotel,
        "food": food,
        "transport": transport,
        "total": total
    }