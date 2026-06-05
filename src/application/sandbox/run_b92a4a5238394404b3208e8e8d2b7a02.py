import os

# Define temperatures
temperatures = {
    'Tokyo': {'fahrenheit': 66, 'celsius': round((66 - 32) * 5/9, 1), 'conditions': 'Sunny'},
    'London': {'fahrenheit': 58, 'celsius': round((58 - 32) * 5/9, 1), 'conditions': 'Cloudy'},
    'New York': {'fahrenheit': 82.4, 'celsius': 28.0, 'conditions': 'Overcast'}
}

# Calculate average temperature in Fahrenheit
avg_fahrenheit = (66 + 58 + 82.4) / 3

# Convert average to Celsius
avg_celsius = (avg_fahrenheit - 32) * 5/9

# Create markdown content
markdown_content = f"""# Global Weather Report

## Overview

This report provides current weather conditions for major cities worldwide.

## Temperature Summary

| City | Temperature (°F) | Temperature (°C) | Conditions |
|------|------------------|------------------|------------|
| Tokyo | {temperatures['Tokyo']['fahrenheit']} | {temperatures['Tokyo']['celsius']} | {temperatures['Tokyo']['conditions']} |
| London | {temperatures['London']['fahrenheit']} | {temperatures['London']['celsius']} | {temperatures['London']['conditions']} |
| New York | {temperatures['New York']['fahrenheit']} | {temperatures['New York']['celsius']} | {tem