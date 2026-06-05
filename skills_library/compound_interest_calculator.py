def run(args: dict):
    import math
    
    # Extract parameters with safe defaults
    principal = args.get('principal', 0)
    rate = args.get('rate', 0)
    years = args.get('years', 0)
    compounds_per_year = args.get('compounds_per_year', 1)
    
    # Validate inputs
    if principal <= 0 or rate < 0 or years <= 0 or compounds_per_year <= 0:
        return "Error: Invalid input values. Please ensure principal > 0, rate >= 0, years > 0, and compounds_per_year > 0."
    
    # Convert rate to decimal
    rate_decimal = rate / 100
    
    # Calculate compound interest: A = P(1 + r/n)^(nt)
    final_amount = principal * ((1 + rate_decimal / compounds_per_year) ** (compounds_per_year * years))
    total_interest = final_amount - principal
    
    # Format the output string
    formatted_output = f"Compound Interest Calculation\n" \
                       f"Principal: ${principal:,.2f}\n" \
                       f"Annual Rate: {rate}%\n" \
                       f"Time Period: {years} years\n" \
                       f"Compounding Frequency: {compounds_per_year} times per year\n" \
                       f"Final Amount: ${final_amount:,.2f}\n" \
                       f"Total Interest Earned: ${total_interest:,.2f}"
    
    return formatted_output