import requests

from bs4 import BeautifulSoup

from langchain.tools import tool

# ---------------------------------------------------
# BROWSER TOOL
# ---------------------------------------------------

@tool
def browser_tool(

    url: str
):

    """
    Open and extract text content from webpages.
    """

    try:

        response = requests.get(

            url,

            timeout=10
        )

        soup = BeautifulSoup(

            response.text,

            "html.parser"
        )

        for script in soup([

            "script",

            "style"
        ]):

            script.extract()

        text = soup.get_text(

            separator=" ",

            strip=True
        )

        return text[:5000]

    except Exception as e:

        return str(e)