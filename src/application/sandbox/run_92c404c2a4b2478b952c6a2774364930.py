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

# Create markdown content line by line
lines = []
lines.append("# 🌍 Global Weather Report")
lines.append("")
lines.append("## Current Temperatures Across Major Cities")
lines.append("")
lines.append("| City | Original Temp | Celsius | Conditions | Source |")
lines.append("|------|--------------|---------|------------|--------|")
lines.append("| Tokyo | 66°F | {:.2f}°C | {} | {} |".format(weather_data['Tokyo']['temp_c'], weather_data['Tokyo']['conditions'], weather_data['Tokyo']['source']))
lines.append("| London | - | 18°C | {} | {} |".format(weather_data['London']['conditions'], weather_data['London']['source']))
lines.append("| New York | - | 28°C