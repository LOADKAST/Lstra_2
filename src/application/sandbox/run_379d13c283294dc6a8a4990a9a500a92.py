import os

# Weather data from web search
weather_data = {
    'Tokyo': {'temp_f': 66, 'temp_c': (66 - 32) * 5/9, 'conditions': 'Overcast', 'source': 'Timeanddate/AccuWeather'},
    'London': {'temp_f': None, 'temp_c': 18, 'conditions': 'Mostly cloudy', 'source': 'The Weather Network'},
    'New York': {'temp_f': None, 'temp_c': 28, 'conditions': 'Clear', 'source': 'The Weather Network'}
}

# Calculate average temperature in Celsius
temps_c = [weather_data[city]['temp_c'] for city in weather_data]
average_temp = sum(temps_c) / len(temps_c)

# Create markdown content
markdown_content = """# 🌍 Global Weather Report

## Current Temperatures Across Major Cities

| City | Original Temp | Celsius | Conditions | Source |
|------|--------------|---------|------------|--------|
| Tokyo | 66°F | {:.2f}°C | {} | {} |
| London | - | 18°C | {} | {} |
| New York | - | 28°C | {} | {} |
| **Average** | - |