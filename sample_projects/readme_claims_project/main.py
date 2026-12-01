from converter import celsius_to_fahrenheit

if __name__ == "__main__":
    for c in (0, 25, 100):
        print(f"{c} C = {celsius_to_fahrenheit(c):.1f} F")
