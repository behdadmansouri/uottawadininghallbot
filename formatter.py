from bs4 import BeautifulSoup
import requests
from config import blacklist, CLASS_NAMES

def construct_message(TARGET_URL):
        elements = fetch_content(TARGET_URL)
        messages = []
        messages.append(cleaner(elements, pro=False))
        messages.append(cleaner(elements, pro=True))
        return messages

def fetch_content(TARGET_URL):
    response = requests.get(TARGET_URL)
    if response.status_code == 200:
        soup = BeautifulSoup(response.text, 'html.parser')
        elements = soup.find_all(class_=CLASS_NAMES)
        return elements
    else:
        print("couldn't fetch content")

def cleaner(elements, pro=False):
    message = ""
    for element in elements:
        clas = element.get("class")

        if CLASS_NAMES[3] in clas:
            message += " ⓥ"
            continue

        if CLASS_NAMES[4] in clas:
            # message += " ⓗ"
            continue

        if CLASS_NAMES[5] in clas:
            message += " 🐟"
            continue

        text = element.get_text(strip=True)
        message += "\n"
        if clas == ['headline', 'headline--4']: message += "\n\n" + emojidesk(text, pro)
        elif CLASS_NAMES[1] in clas:
            message += emojitime(text, pro)
        elif CLASS_NAMES[2] in clas: message += text[20:]
    
    message = message.strip("\n")
    pro_message = remove_vegan(message)
    pro_message = remove_emptydates(pro_message)
    pro_message = remove_moon_between_threeemoji(pro_message)
    pro_message = remove_threeemoji(pro_message)
    return message[80:] if not pro else pro_message
    

def remove_threeemoji(input_string):
    lines = input_string.split('\n')
    prev_line_three_emoji = False
    output_lines = []

    for line in lines:
        if line[0] in "🌍🍝👉🥗🧠🍗":
            if prev_line_three_emoji:
                output_lines.pop()
            prev_line_three_emoji = True
        else:
            prev_line_three_emoji = False
        output_lines.append(line)

    return '\n'.join(output_lines)

def remove_moon_between_threeemoji(input_string):
    lines = input_string.split('\n')
    prev_line_moon = False
    output_lines = []

    for line in lines:
        if line[0] in "🌍🍝👉🥗🧠🍗":
            if prev_line_moon:
                output_lines.pop()
        output_lines.append(line)
        prev_line_moon = True if line[0] in "🌚" else False
    
    if output_lines[-1] == "🌚":
        output_lines.pop()
    return '\n'.join(output_lines)

def remove_emptydates(input_string):
    lines = input_string.split('\n')
    prev_line_three_emoji = False
    output_lines = []

    for line in lines:
        if line[0] in "☀️🌞🌚":
            if prev_line_three_emoji:
                output_lines.pop()
            prev_line_three_emoji = True
        else:
            prev_line_three_emoji = False
        output_lines.append(line)

    return '\n'.join(output_lines)


def remove_vegan(message):
    lines = message.split('\n')
    lines = lines[1:]
    filtered_lines = [line for line in lines if line.strip() not in blacklist and not line.strip().endswith("ⓥ")]
    return '\n'.join(filtered_lines)

def emojitime(text, pro):
    if text == "Breakfast":
        return "☀️Breakfast" if not pro else "☀️"
    elif text == "Dinner":
        return "🌚Dinner" if not pro else "🌚"
    elif text == "Lunch":
        return "🌞Lunch" if not pro else "🌞"
    else: return text

def emojidesk(text, pro):
    if text == "Grill":
        return "🍗🍖🌭Grill" if not pro else "🍗🍖🌭"
    elif text == "Mind Body Soul":
        return "🧠🧘🎶Mind Body Soul" if not pro else "🧠🧘🎶"
    elif text == "Pure/Plant Base":
        return "🥗🥦🥬Plant" if not pro else "🥗🥦🥬"
    elif text == "Service Minute":
        return "👉🍳🍜Service" if not pro else "👉🍳🍜"
    elif text == "Trattoria":
        return "🍝🍕🍅Italian" if not pro else "🍝🍕🍅"
    elif text == "World Flavours":
        return "🌍🌎🌍World" if not pro else "🌍🌎🌍"
    else: return text
