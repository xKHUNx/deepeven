# A deliberately irrelevant tool. It is here to check that the agent picks the
# right tool for the job instead of calling everything it is given.
def get_weather(city: str) -> str:
    return f"Sunny, 31°C in {city}"
