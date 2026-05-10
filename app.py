import os
from flask import Flask, request, jsonify, render_template
from owlready2 import get_ontology
import openai
import json
import re

app = Flask(__name__,
            static_folder='static',
            template_folder='templates')

# ---- Ontology loading ----
ONTO_FILE = os.path.join(os.path.dirname(__file__), "cars.owl")
onto = get_ontology(ONTO_FILE).load()

# ---- OpenRouter API setup ----
OPENROUTER_API_KEY = "YOUR_OPENROUTER_API_KEY_HERE"  # <-- Put your key here.
client = openai.OpenAI(api_key=OPENROUTER_API_KEY)
client.base_url = "https://openrouter.ai/api/v1"

# ---- UI Pages ----
@app.route('/')
def serve_index():
    return render_template('index.html')

@app.route('/add_car.html')
def serve_addcar():
    return render_template('add_car.html')

# ---- Car search API ----
@app.route('/api/cars')
def api_cars():
    q_make = request.args.get('make', '').strip().lower()
    q_model = request.args.get('model', '').strip().lower()
    q_country = request.args.get('country', '').strip().lower()
    q_transmission = request.args.get('transmission', '').strip().lower()
    q_year = request.args.get('year', '').strip()
    q_price = request.args.get('price', '').strip()
    q_characteristic = request.args.get('characteristic', '').strip().lower()

    Car = onto.search_one(iri="*Car")
    car_indivs = [i for i in Car.instances() if Car in i.is_a]

    def get_val(obj, prop):
        return getattr(obj, prop)[0].name if getattr(obj, prop, []) else ""
    def get_list(obj, prop):
        return [v.name for v in getattr(obj, prop, [])]
    def get_data(obj, prop):
        val = getattr(obj, prop, [""])
        if val and hasattr(val[0], "value"):
            return val[0].value
        elif val:
            return val[0]
        else:
            return ""

    results = []
    for car in car_indivs:
        car_make = get_val(car, "hasMake")
        car_model = get_val(car, "hasModel")
        car_country = get_val(car, "hasOriginCountry")
        car_trans = get_val(car, "hasTransmissionType")
        car_year_raw = get_data(car, "hasYear")
        car_price_raw = get_data(car, "hasPrice")
        try:
            car_year = int(float(car_year_raw))
        except:
            car_year = ""
        try:
            car_price = int(float(car_price_raw))
        except:
            car_price = ""
        car_characteristics = get_list(car, "hasCharacteristic")

        if q_make and q_make not in car_make.lower(): continue
        if q_model and q_model not in car_model.lower(): continue
        if q_country and q_country not in car_country.lower(): continue
        if q_transmission and q_transmission not in car_trans.lower(): continue
        if q_year:
            try:
                if car_year == "" or car_year != int(q_year):
                    continue
            except:
                continue
        if q_price:
            try:
                if car_price == "" or car_price > int(float(q_price)):
                    continue
            except:
                continue
        if q_characteristic:
            char_names = [c.lower() for c in car_characteristics]
            if q_characteristic not in char_names:
                continue

        results.append({
            "car": car.name,
            "make": car_make,
            "model": car_model,
            "country": car_country,
            "transmission": car_trans,
            "year": car_year,
            "price": car_price,
            "characteristics": car_characteristics
        })

    return jsonify(results)

# ---- Car details API ----
@app.route('/api/cars/<car_name>')
def car_details(car_name):
    Car = onto.search_one(iri="*Car")
    car_indiv = onto.search_one(iri="*" + car_name)
    if not car_indiv or Car not in car_indiv.is_a:
        return jsonify({"error": "Not found"}), 404

    def get_val(obj, prop):
        return getattr(obj, prop)[0].name if getattr(obj, prop, []) else ""
    def get_list(obj, prop):
        return [v.name for v in getattr(obj, prop, [])]
    def get_data(obj, prop):
        val = getattr(obj, prop, [""])
        if val and hasattr(val[0], "value"):
            return val[0].value
        elif val:
            return val[0]
        else:
            return ""
    img_url = get_data(car_indiv, "hasImageURL")
    try:
        year = int(float(get_data(car_indiv, "hasYear")))
    except:
        year = ""
    try:
        price = int(float(get_data(car_indiv, "hasPrice")))
    except:
        price = ""

    data = {
        "car": car_indiv.name,
        "generation": get_val(car_indiv, "hasGeneration"),
        "make": get_val(car_indiv, "hasMake"),
        "model": get_val(car_indiv, "hasModel"),
        "country": get_val(car_indiv, "hasOriginCountry"),
        "transmission": get_val(car_indiv, "hasTransmissionType"),
        "characteristics": get_list(car_indiv, "hasCharacteristic"),
        "year": year,
        "price": price,
        "image": img_url
    }
    return jsonify(data)

# ---- Add Car API ----
@app.route('/api/add_car', methods=['POST'])
def add_car():
    data = request.json
    car_name = data.get('car_name', '').strip()
    car_make = data.get('car_make', '').strip()
    car_model = data.get('car_model', '').strip()
    country = data.get('country', '').strip()
    transmission = data.get('transmission', '').strip()
    year = data.get('year')
    price = data.get('price')
    characs = data.get('characteristics', [])

    with onto:
        MakeClass = onto.search_one(iri="*CarMake")
        if not MakeClass:
            return jsonify({"success": False, "message": "Ontology error: CarMake class not found"})
        make_indiv = onto.search_one(iri="*"+car_make) or MakeClass(car_make)

        ModelClass = onto.search_one(iri="*CarModel")
        model_indiv = onto.search_one(iri="*"+car_model) or ModelClass(car_model)

        CountryClass = onto.search_one(iri="*CarOriginCountry")
        country_indiv = onto.search_one(iri="*"+country) or CountryClass(country)

        TransClass = onto.search_one(iri="*CarTransmissionType")
        trans_indiv = onto.search_one(iri="*"+transmission) or TransClass(transmission)

        CarClass = onto.search_one(iri="*Car")
        if not CarClass:
            return jsonify({"success": False, "message": "Ontology error: Car class not found"})
        new_car = CarClass(car_name)
        new_car.hasMake = [make_indiv]
        new_car.hasModel = [model_indiv]
        new_car.hasOriginCountry = [country_indiv]
        new_car.hasTransmissionType = [trans_indiv]
        new_car.hasYear = [year]
        new_car.hasPrice = [price]

        CharacteristicClass = onto.search_one(iri="*CarCharacteristic")
        ch_list = []
        for c in characs:
            char_indiv = onto.search_one(iri="*"+c)
            if not char_indiv and CharacteristicClass:
                char_indiv = CharacteristicClass(c)
            if char_indiv:
                ch_list.append(char_indiv)
        new_car.hasCharacteristic = ch_list

        try:
            onto.save(file=ONTO_FILE)
        except Exception as e:
            return jsonify({"success": False, "message": f"Error saving ontology: {e}"})
    return jsonify({"success":True, "message": "Car added successfully!"})

# ---- Chatbot API ----
@app.route('/api/chatbot', methods=['POST'])
def chatbot():
    user_msg = request.json.get('message', '')
    if not user_msg:
        return jsonify({"reply": "Please type a message!", "cars": []})

    system_prompt = (
        "You are a car inventory assistant. For each English user request, output only a JSON object with one or more of "
        "the following keys as appropriate: make, model, country, transmission, year, price (meaning user's max price), and characteristic. "
        "If the question is not relevant to cars, ONLY output {'out_of_scope':true}."
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_msg},
    ]

    try:
        chat_response = client.chat.completions.create(
            model="openai/gpt-3.5-turbo",
            messages=messages,
            max_tokens=120,
            temperature=0.0
        )
        answer = chat_response.choices[0].message.content.strip()
    except Exception as e:
        return jsonify({"reply": f"Chatbot error: {e}", "cars": []})

    try:
        answer = answer.replace("None", "null")
        obj = json.loads(re.sub("'", '"', answer))
    except Exception:
        obj = {}

    if isinstance(obj, dict) and obj.get('out_of_scope'):
        return jsonify({"reply":"Sorry, I can answer only about cars in the inventory. No cars found.", "cars":[]})

    filters = {}
    for key in ['make','model','country','transmission','year','price','characteristic']:
        if key in obj and str(obj[key]).strip():
            filters[key] = str(obj[key])

    with app.test_request_context('/api/cars', method='GET', query_string=filters):
        response = api_cars()
        cars = response.json if hasattr(response, "json") else response.get_json()
    if cars:
        reply = f"Found {len(cars)} car(s) matching your request."
    else:
        reply = "No cars found matching your request."
    return jsonify({"reply":reply, "cars":cars})

if __name__ == "__main__":
    app.run(debug=True)