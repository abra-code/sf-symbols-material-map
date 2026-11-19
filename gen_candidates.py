#!/usr/bin/env python3
"""Tag-driven candidate generation for SF Symbols -> Material Symbols matching.

Primary signal is Google's per-symbol search metadata (tags), not the Material
name. SF is shape-descriptive (gearshape, magnifyingglass, xmark); Material is
semantic (settings, search, close). A small synonym SEED bridges SF stems to
plain-English concept words, which are then looked up in Material's tag index
and ranked by popularity. Name-substring matching is a secondary fallback.

CLI:
  python3 gen_candidates.py names.txt > candidates.json   # generate for a list
  python3 gen_candidates.py --validate                    # recall vs the pilot
"""
import json
import os
import sys

import render

STYLE = "Rounded"
MAX_CANDS = 5

# Tokens that mark a variant rather than a concept.
DROP = {"fill", "slash", "circle", "square", "rectangle", "badge"}
STOP = {"and", "on", "of", "to", "the", "with", "a"}

# SF stem -> plain concept words that appear in Material tags/names.
# Keyed by single SF tokens unless a dotted phrase is needed to disambiguate.
SEED = {
    "house": ["home", "house", "cottage"], "gearshape": ["settings", "gear"],
    "gear": ["settings"], "magnifyingglass": ["search", "zoom"],
    "line.3.horizontal": ["menu"], "ellipsis": ["more", "pending"],
    "xmark": ["close", "clear", "cancel"], "plus": ["add"], "minus": ["remove"],
    "checkmark": ["check", "done", "task"], "chevron": ["chevron", "expand"],
    "arrow": ["arrow"], "up": ["upward", "up"], "down": ["downward", "down"],
    "left": ["back", "left", "west"], "right": ["forward", "right", "east"],
    "clockwise": ["refresh", "sync", "rotate", "autorenew"],
    "trianglehead": ["sync", "autorenew"], "circlepath": ["sync", "autorenew"],
    "trash": ["delete", "trash"], "pencil": ["edit", "create"],
    "arrowshape": ["arrow"], "paperplane": ["send"], "paperclip": ["attach", "attachment"],
    "doc": ["description", "document", "file", "draft", "drive"],
    "document": ["description", "document", "file", "draft", "drive"],
    "folder": ["folder"], "link": ["link"], "slider": ["tune", "filter"],
    "bookmark": ["bookmark"], "star": ["star", "grade"], "heart": ["favorite", "heart"],
    "hand": ["hand"], "thumbsup": ["thumb up"], "thumbsdown": ["thumb down"],
    "flag": ["flag"], "tag": ["sell", "label", "offer", "tag"], "gift": ["gift"],
    "envelope": ["mail", "email"], "bell": ["notifications", "bell"],
    "phone": ["call", "phone"], "message": ["chat", "message", "comment"],
    "bubble": ["chat", "comment"], "person": ["person", "account"],
    "person.2": ["group", "people"], "person.3": ["group", "people"],
    "document.on.document": ["copy", "content copy"],
    "play": ["play"], "pause": ["pause"], "stop": ["stop"], "forward": ["fast forward", "forward"],
    "backward": ["rewind", "back"], "speaker": ["volume", "sound"], "wave": ["volume"],
    "mic": ["mic", "microphone"], "microphone": ["mic", "microphone"],
    "camera": ["camera", "photo camera"], "photo": ["image", "photo"], "video": ["video", "videocam"],
    "eye": ["visibility", "eye"], "lock": ["lock"], "open": ["open"],
    "calendar": ["calendar", "event", "date"], "clock": ["schedule", "time", "clock"],
    "map": ["map"], "location": ["near me", "navigation", "location", "place"],
    "mappin": ["location", "place", "pin"], "cart": ["cart", "shopping"],
    "creditcard": ["credit card", "payment"], "info": ["info"],
    "questionmark": ["help"], "exclamationmark": ["warning", "error", "priority"],
    "triangle": ["warning"], "wifi": ["wifi"], "sun": ["light", "sunny", "brightness"],
    "moon": ["dark", "night", "bedtime"], "bolt": ["flash", "bolt", "energy"],
    "cloud": ["cloud"], "gauge": ["speed", "gauge"], "bag": ["bag", "shopping"],
    "bin": ["delete"], "power": ["power"], "wrench": ["build", "settings"],
    "hammer": ["build", "construction"], "printer": ["print"], "key": ["key", "password"],
    "globe": ["language", "public", "globe"], "bookmark.fill": ["bookmark"],
    "cart.fill": ["shopping cart"], "battery": ["battery"], "wifi.slash": ["wifi off"],
    "scissors": ["cut", "content cut"], "doc.on.doc": ["copy"], "square.and.arrow.up": ["share", "ios share"],
    "square.and.arrow.down": ["download"], "square.and.pencil": ["edit", "edit square", "compose"],
    "text": ["text", "format"], "textformat": ["format", "text"], "bold": ["bold", "format bold"],
    "italic": ["italic"], "list": ["list"], "checklist": ["checklist", "list"],
    "calendar.badge.plus": ["event"], "cross": ["medical", "health"], "heart.text.square": ["health"],
    "pills": ["medication", "pharmacy"], "stethoscope": ["health"], "bandage": ["healing"],
    "figure.walk": ["walk", "directions walk"], "car": ["car", "directions car"],
    "bus": ["bus", "directions bus"], "tram": ["tram"], "airplane": ["flight", "airplane"],
    "bicycle": ["bike", "directions bike"], "fuelpump": ["gas", "fuel"],
    "fork.knife": ["restaurant", "dining"], "cup.and.saucer": ["coffee", "cafe"],
    "cart.badge.plus": ["add shopping cart"], "bag.fill": ["shopping bag"],
    "thermometer": ["thermostat", "temperature"], "drop": ["water", "humidity", "drop"],
    "snowflake": ["ac unit", "cold"], "flame": ["fire", "whatshot"], "leaf": ["eco", "leaf"],
    "speaker.slash": ["volume off"], "headphones": ["headphones"], "tv": ["tv"],
    "desktopcomputer": ["computer", "desktop"], "laptopcomputer": ["laptop"],
    "keyboard": ["keyboard"], "display": ["monitor", "desktop"], "iphone": ["smartphone", "phone"],
    "gamecontroller": ["games", "sports esports"], "wifi.router": ["router"],
    "antenna.radiowaves.left.and.right": ["signal", "broadcast"], "dot.radiowaves": ["signal"],
    "qrcode": ["qr code"], "barcode": ["barcode"], "creditcard.fill": ["credit card"],
    "banknote": ["payments", "money"], "dollarsign": ["attach money", "dollar"],
    "percent": ["percent"], "chart.bar": ["bar chart", "chart"], "chart.pie": ["pie chart"],
    "chart.line.uptrend.xyaxis": ["trending up", "analytics"], "function": ["functions"],
    "sum": ["functions", "sum"], "at": ["alternate email", "at"], "number": ["tag", "number"],
    "bell.badge": ["notifications active"], "shippingbox": ["package", "inventory"],
    "shippingbox.fill": ["package"], "archivebox": ["archive", "inventory"],
    "tray": ["inbox", "tray"], "externaldrive": ["storage", "hard drive"],
    "internaldrive": ["storage"], "server.rack": ["dns", "storage"],
    "square.grid.2x2": ["apps", "grid", "dashboard"], "rectangle.grid.1x2": ["dashboard"],
    "list.bullet": ["list", "format list bulleted"], "list.number": ["format list numbered"],
    "arrow.up.arrow.down": ["swap vert", "sort", "import export"], "arrow.left.arrow.right": ["swap horiz"],
    "arrow.uturn.left": ["undo"], "arrow.uturn.right": ["redo"], "arrow.uturn.backward": ["undo"],
    "arrow.uturn.forward": ["redo"], "arrow.up.left.and.arrow.down.right": ["fullscreen", "open in full"],
    "arrow.down.right.and.arrow.up.left": ["close fullscreen", "fullscreen exit"],
    "shuffle": ["shuffle"], "repeat": ["repeat"], "backward.end": ["skip previous"],
    "forward.end": ["skip next"], "powersleep": ["power"], "bolt.fill": ["flash on", "bolt"],
    "bolt.slash": ["flash off"], "wand.and.stars": ["auto fix", "magic"],
    "sparkles": ["auto awesome", "sparkle"], "crown": ["crown", "premium"],
    "trophy": ["trophy", "emoji events"], "medal": ["medal", "military tech"],
    "rosette": ["verified", "workspace premium"], "shield": ["shield", "security"],
    "checkmark.shield": ["verified user", "security"], "exclamationmark.shield": ["gpp maybe"],
    "lock.shield": ["security", "privacy"], "faceid": ["face", "face id"], "touchid": ["fingerprint"],
    "eye.slash": ["visibility off"], "bell.slash": ["notifications off"],
    "mic.slash": ["mic off"], "video.slash": ["videocam off"], "location.slash": ["location off"],
    "hand.raised": ["front hand", "block"], "nosign": ["block", "do not disturb"],
    "power.circle": ["power"], "play.circle": ["play circle"], "pause.circle": ["pause circle"],
    "stop.circle": ["stop circle"], "questionmark.circle": ["help"], "info.circle": ["info"],
    "exclamationmark.circle": ["error"], "checkmark.circle": ["check circle"],
    "xmark.circle": ["cancel"], "plus.circle": ["add circle"], "minus.circle": ["remove circle"],
    "person.circle": ["account circle"], "globe.americas": ["public", "language"],
    "calendar.badge.clock": ["schedule", "event"], "clock.arrow.circlepath": ["history", "restore"],
    "arrow.counterclockwise": ["history", "undo", "restore"], "deskclock": ["alarm"],
    "alarm": ["alarm"], "timer": ["timer"], "stopwatch": ["timer", "av timer"],
    "hourglass": ["hourglass"], "calendar.day.timeline.left": ["timeline"],
    # extensions added while running the bigger pilot (recoverable no-candidates)
    "applewatch": ["watch"], "homepod": ["speaker"], "powerplug": ["power", "electrical"],
    "memorychip": ["memory"], "opticaldisc": ["album", "disc"], "simcard": ["sim card"],
    "sdcard": ["sd card", "sd storage"], "personalhotspot": ["wifi tethering", "hotspot"],
    "eurosign": ["euro"], "pawprint": ["pets"], "parkingsign": ["local parking", "parking"],
    "facemask": ["masks", "mask"], "paintbrush": ["brush"], "graduationcap": ["school"],
    "binoculars": ["binoculars", "search"], "umbrella": ["umbrella", "beach access"],
    "briefcase": ["work", "business center"], "suitcase": ["luggage", "work"],
    "backpack": ["backpack"], "book": ["book", "menu book"], "books": ["library books"],
    "newspaper": ["newspaper", "feed"], "lightbulb": ["lightbulb", "tips and updates"],
    "ruler": ["straighten", "design services"], "pin": ["push pin", "place"],
    "binocular": ["search"], "syringe": ["vaccines"], "lungs": ["pulmonology"],
    "facemask.fill": ["masks"], "ferry": ["directions boat"], "sailboat": ["sailing", "directions boat"],
    "scooter": ["electric scooter", "moped"], "tram": ["tram"], "carrot": ["nutrition"],
    "birthday": ["cake"], "cake": ["cake"], "wineglass": ["wine bar", "local bar"],
    "tree": ["park", "forest", "nature"], "bird": ["raven"], "fish": ["set meal", "phishing"],
    "tortoise": ["pets"], "smoke": ["detector smoke", "smoke free"], "wind": ["air", "wind power"],
    "tornado": ["storm", "cyclone"], "snowflake": ["ac unit", "weather snowy"],
    "humidity": ["humidity percentage", "water drop"], "sunrise": ["wb twilight"],
    "sunset": ["wb twilight"], "metronome": ["music note"], "music": ["music note", "library music"],
    "headphones": ["headphones"], "keyboard": ["keyboard"], "printer": ["print"],
    "ear": ["hearing", "ear"], "eyeglasses": ["eyeglasses", "visibility"],
    "shield": ["shield", "security"], "key": ["key", "vpn key"], "nosign": ["block", "do not disturb"],
    "qrcode": ["qr code", "qr code 2"], "barcode": ["barcode"], "globe": ["public", "language"],
    # gaps surfaced by the 194-icon bigger pilot: seed the target's space-form so it
    # both token-overlaps and exact-matches (exact treats underscore == space).
    "arrow.up.right.square": ["open in new"], "bubble.left.and.bubble.right": ["forum", "question answer"],
    "camera.viewfinder": ["center focus weak", "center focus"], "character": ["text fields"],
    "checkmark.seal": ["verified"], "seal": ["verified"], "cloud.bolt": ["thunderstorm"],
    "cloud.rain": ["rainy"], "cloud.snow": ["weather snowy"], "cpu": ["memory"],
    "dollarsign.circle": ["monetization on"], "dot.radiowaves.left.and.right": ["sensors"],
    "envelope.open": ["drafts"], "figure.2": ["group"], "line.3.horizontal.decrease": ["filter list"],
    "music.note.list": ["queue music", "playlist play"], "network": ["hub", "lan"],
    "phone.down": ["call end"], "rectangle.portrait.and.arrow.right": ["logout"],
    "sidebar.left": ["left panel open"], "sidebar": ["view sidebar", "left panel open"],
    "takeoutbag.and.cup.and.straw": ["takeout dining"], "aligncenter": ["format align center"],
    "alignleft": ["format align left"], "alignright": ["format align right"],
    "tray.and.arrow.down": ["move to inbox"], "tray.and.arrow.up": ["outbox"],
    "truck.box": ["local shipping"], "truck": ["local shipping"], "xmark.octagon": ["dangerous"],
    # --- SF base stems that produced ZERO candidates (tier:none) because the
    # stem is neither a Material tag word nor a Material name token, so nothing
    # was rendered or reviewed. Surfaced by the `hifispeaker -> speaker` gap.
    # Seed each to its target's SPACE-form so it exact-matches (underscore==space).
    "hifispeaker": ["speaker"], "hifireceiver": ["audio video receiver", "speaker"],
    "airpods": ["earbuds"], "earpods": ["earbuds"], "airpodspro": ["earbuds"],
    "airpodsmax": ["headphones"],
    "soccerball": ["sports soccer"], "tennisball": ["sports tennis"],
    "rugbyball": ["sports rugby"], "basketball": ["sports basketball"],
    "baseball": ["sports baseball"], "volleyball": ["sports volleyball"],
    "football": ["sports football"], "sportscourt": ["stadium"],
    "snowboard": ["snowboarding"], "surfboard": ["surfing"],
    "theatermasks": ["comedy mask", "domino mask"], "tshirt": ["apparel", "checkroom"],
    "teddybear": ["toys"], "puzzlepiece": ["extension"],
    "paintpalette": ["palette", "color lens"], "swatchpalette": ["palette"],
    "computermouse": ["mouse"], "magicmouse": ["mouse"],
    "faxmachine": ["fax"], "cablecar": ["cable car"], "lightrail": ["tram"],
    "ant": ["bug report", "emoji nature"], "staroflife": ["medical services", "emergency"],
    "helm": ["sailing", "directions boat"], "sailboat": ["sailing"],
    "oilcan": ["oil barrel"], "lizard": ["pets"], "tortoise": ["pets"], "hare": ["pets"],
    "siri": ["mic", "assistant"], "moonrise": ["wb twilight"], "moonset": ["wb twilight"],
    "moonphase": ["nightlight"], "dehumidifier": ["humidity high", "water drop"],
    "humidifier": ["humidity high", "water drop"], "magsafe": ["battery charging full"],
    "batteryblock": ["battery full"], "powercord": ["power settings new"],
    "poweron": ["power settings new"], "poweroff": ["power settings new"],
    "togglepower": ["power settings new"], "macmini": ["computer"],
    "macstudio": ["computer"], "macpro": ["computer", "dns"],
    "xserve": ["dns", "storage"], "studentdesk": ["school"],
    "allergens": ["allergy"], "lanyardcard": ["badge"], "pianokeys": ["piano"],
    "guitars": ["music note"], "arrowkeys": ["keyboard"],
    "safari": ["travel explore", "explore"], "livephoto": ["motion photos on"],
    "slowmo": ["slow motion video"], "playpause": ["play pause"],
    "recordingtape": ["album"], "applepencil": ["stylus note", "edit"],
    "digitalcrown": ["watch button press", "settings"], "opticaldiscdrive": ["album"],
    "mediastick": ["cast", "smart display"], "videoprojector": ["cast", "smart display"],
    "lifepreserver": ["support agent", "help"], "steeringwheel": ["steering wheel heat"],
    "scalemass": ["scale", "monitor weight"], "parkinglight": ["local parking"],
    "warninglight": ["warning"], "brakesignal": ["warning"], "tablecells": ["table chart"],
    "computer": ["computer"], "macwindow": ["web asset", "browser updated"],
}

# SF word -> Fluent words (Fluent icon-name tokens or metadata "metaphor" keywords). Fluent names
# describe the drawing more than Material's do (arrow_circle_up, chevron_double_left), so most SF
# words match as they are; this table covers the words that differ. Same phrase rules as SEED.
FLUENT_SEED = {
    "magnifyingglass": ["search", "zoom"], "xmark": ["dismiss"], "trash": ["delete"],
    "house": ["home"], "gearshape": ["settings"], "gear": ["settings"], "bolt": ["flash"],
    "thermometer": ["temperature"], "plus": ["add"], "minus": ["subtract"], "ellipsis": ["more"],
    "checkmark": ["checkmark"], "envelope": ["mail"], "doc": ["document"], "document": ["document"],
    "bubble": ["chat", "comment"], "message": ["chat"], "photo": ["image"], "pencil": ["edit"],
    "bell": ["alert"], "phone": ["call"], "mappin": ["location"], "paperplane": ["send"],
    "paperclip": ["attach"], "slider": ["options"], "switch": ["toggle"], "sparkles": ["sparkle"],
    "creditcard": ["payment"], "bag": ["shopping bag"], "printer": ["print"],
    "display": ["desktop"], "desktopcomputer": ["desktop"], "laptopcomputer": ["laptop"],
    "iphone": ["phone"], "ipad": ["tablet"], "applewatch": ["smartwatch"], "gamecontroller": ["games"],
    "paintbrush": ["paint brush"], "scissors": ["cut"], "flame": ["fire"], "drop": ["drop"],
    "snowflake": ["snowflake"], "film": ["filmstrip"], "shippingbox": ["box"],
    "cross": ["medical"], "pills": ["pill"], "dollarsign": ["currency dollar"],
    "eurosign": ["currency euro"], "hare": ["animal rabbit"], "tortoise": ["animal turtle"],
    "pawprint": ["animal paw print"], "bird": ["animal bird"], "fish": ["animal fish"],
    "ant": ["bug"], "ladybug": ["bug"], "graduationcap": ["hat graduation"],
    "suitcase": ["briefcase"], "lifepreserver": ["lifebuoy"], "puzzlepiece": ["puzzle piece"],
    "steeringwheel": ["steering wheel"], "fuelpump": ["gas pump"], "sofa": ["couch"],
    "cursorarrow": ["cursor"], "pointer": ["cursor"], "hifispeaker": ["speaker"],
    "homepod": ["speaker"], "airpods": ["earbuds"], "car": ["vehicle car"], "bus": ["vehicle bus"],
    "truck": ["vehicle truck"], "bicycle": ["vehicle bicycle"], "tram": ["vehicle subway"],
    "train": ["vehicle subway"], "ferry": ["vehicle ship"], "sailboat": ["vehicle ship"],
    "airplane": ["airplane"], "globe": ["globe"], "speaker": ["speaker"],
    # arrows, chevrons and their directions (SF forward/backward are right/left in left-to-right UI)
    "arrowshape": ["arrow"], "arrowtriangle": ["caret", "triangle"], "arrowkeys": ["keyboard", "arrow"],
    "forward": ["right", "forward", "next", "ltr"], "backward": ["left", "back", "previous", "rtl"],
    "to.line": ["export"], "right": ["right", "ltr"], "left": ["left", "rtl"],
    "uturn": ["hook", "undo", "redo", "reply"], "turn": ["turn"],
    "clockwise": ["clockwise", "rotate"], "counterclockwise": ["counterclockwise", "rotate"],
    "circlepath": ["sync", "repeat", "clockwise"], "dotted": ["dashes", "dotted"],
    "zigzag": ["zigzag"], "bounce": ["bounce"], "branch": ["branch", "split"], "merge": ["merge"],
    "2": ["double"],                     # chevron.down.2, chevron.up.dotted.2: Fluent's *_double_*
    # figures: Fluent's only full-body people are accessibility, person_running, person_walking and
    # wheelchair_access (plain `sport` is two balls); sports otherwise match sport_<ball> by name
    "figure": ["accessibility", "person", "walking", "running"], "run": ["running"],
    "walk": ["walking"], "roll": ["wheelchair", "accessibility"],
    "stand": ["person", "standing"],
    "fall": ["fall"], "american": ["american football"], "football": ["american football"],
    "soccer": ["soccer"], "basketball": ["basketball"], "baseball": ["baseball"],
    "hockey": ["hockey"], "cricket": ["cricket"], "tennis": ["tennis"],
    # insets: a filled region inside a frame is a Fluent panel or layout; SF says where it sits
    "inset": ["panel", "layout"], "rectangle": ["rectangle", "landscape"],
    "on.rectangle": ["multiple"], "stack": ["multiple", "stack"],
    "lefthalf": ["left", "panel"], "leadinghalf": ["left", "panel"], "righthalf": ["right", "panel"],
    "trailinghalf": ["right", "panel"], "tophalf": ["top", "panel"], "bottomhalf": ["bottom", "panel"], "leftthird": ["left", "third"],
    "leadingthird": ["left", "third"], "rightthird": ["right", "third"],
    "trailingthird": ["right", "third"], "topthird": ["top"], "bottomthird": ["bottom"],
    "topleft": ["top", "left"], "topleading": ["top", "left"], "topright": ["top", "right"],
    "toptrailing": ["top", "right"], "bottomleft": ["bottom", "left"],
    "bottomleading": ["bottom", "left"], "bottomright": ["bottom", "right"],
    "bottomtrailing": ["bottom", "right"],
    # cars and phones: Fluent's side view of a car is vehicle_car_profile; a phone with waves vibrates
    "side": ["profile"], "radiowaves": ["vibrate"],
    # batch 3: clouds are Fluent weather icons; a lock is lock_closed (Fluent has no bare lock;
    # ranked_for drops "closed" for open locks); SF's wave.3.* are signal arcs
    "cloud": ["cloud", "weather"], "lock": ["lock", "closed"],
    "light": ["lightbulb", "light"], "wave": ["wave", "wifi", "communication"],
    "hexagongrid": ["hexagon", "grid"], "hexagonpath": ["hexagon"],
    # batch 4: Apple's car shapes are Fluent cars and trucks; EV plugs and chargers; Beats products
    "carseat": ["seat"], "convertible": ["vehicle", "car"], "suv": ["vehicle", "car"],
    "pickup": ["truck"], "ev": ["plug", "charge", "vehicle"], "plug": ["plug"],
    "charger": ["plug", "charge"], "beats": ["headphones", "earbuds", "speaker"],
    "fitpro": ["earbuds"], "powerbeats": ["earbuds"], "studiobuds": ["earbuds"],
    "beats.pill": ["speaker"],
    # batch 5: waveforms are Fluent pulses and sound waves; capsules are pills and ovals; SF's
    # point.* are points and paths; dot.* draw a dot or record mark
    "waveform": ["pulse", "sound", "wave", "data", "line"], "capsule": ["pill", "oval"],
    "digitalcrown": ["smartwatch", "crown"], "ipod": ["music", "note"],
    "dot": ["record", "circle", "dot"], "point": ["point", "flow", "dot"],
    "character": ["text", "font"],
    # batch 6: Apple computers and TV are Fluent laptops, desktops and TVs; car parts are vehicle
    # glyphs; a humidifier is a drop; Photos memories are images
    "macbook": ["laptop"], "macmini": ["desktop"], "macpro": ["desktop", "server"],
    "appletv": ["tv"], "batteryblock": ["battery"], "windshield": ["vehicle", "car"],
    "headlight": ["lightbulb", "vehicle", "car"], "axle": ["vehicle", "car"],
    "engine": ["vehicle", "car"], "humidifier": ["drop", "humidity"],
    "memories": ["image", "photo"], "distribute": ["distributed", "align"],
    # batch 8: moon phases are Fluent moons; card suits are playing cards; comparison signs are
    # math symbols (notequal is equal_off); car indicators are vehicle glyphs; an arcade stick is
    # a joystick; toll tags are wireless payment; an AirTag is a location ripple
    "moonphase": ["weather", "moon"], "octagon": ["pentagon", "shapes"],
    "suit.diamond": ["diamond"], "suit.club": ["playing", "cards"],
    "suit.spade": ["playing", "cards"], "widget": ["apps", "grid", "card"],
    "divide": ["math", "symbols"], "greaterthanorequalto": ["math", "symbols", "equal"],
    "lessthanorequalto": ["math", "symbols", "equal"], "notequal": ["equal", "off"],
    "soccerball": ["sport", "soccer"], "arcade": ["joystick", "games"],
    "brakesignal": ["warning", "vehicle"], "abs": ["vehicle", "car", "warning"],
    "electronic": ["payment", "wireless", "vehicle"], "airtag": ["location", "ripple"],
    "squareshape": ["square", "shapes", "multiple"], "spatial": ["camera", "video"],
    # batch 9: animals, clothes and food are Fluent animal_*, shirt and food glyphs; Mac Studio is a
    # desktop; < and > are chevrons; speed units are gauges; wind and smoke are weather glyphs
    "cat": ["animal", "cat"], "lizard": ["animal"], "pet": ["animal", "paw"],
    "binoculars": ["glasses"], "coat": ["clothes", "hanger", "shirt"], "jacket": ["shirt", "clothes"],
    "popcorn": ["food"], "cylinder": ["database"], "delete": ["backspace"], "entry": ["door"],
    "greaterthan": ["chevron", "right"], "lessthan": ["chevron", "left"], "horn": ["megaphone"],
    "macstudio": ["desktop"], "macwindow": ["window"], "microphone": ["mic"],
    "moonrise": ["weather", "moon"], "moonset": ["weather", "moon"], "oilcan": ["drop"],
    "righttriangle": ["triangle"], "sharedwithyou": ["share", "people"], "sportscourt": ["sport"],
    "tennisball": ["sport"], "tsa": ["lock", "luggage"], "wind": ["weather", "squalls", "blowing"],
    "aqi": ["weather", "haze"], "kph": ["top", "speed", "gauge"], "mph": ["top", "speed", "gauge"],
    "playpause": ["play", "pause"], "plusminus": ["add", "subtract"], "purchased": ["bag", "cart"],
    "recordingtape": ["voicemail"], "smoke": ["weather", "fog", "haze"], "icloud": ["cloud"],
    "retarder": ["warning", "vehicle"], "traction": ["vehicle", "car"], "carbon": ["cloud", "weather"],
    "squares": ["square", "multiple"],
    # batch 10: Apple products and services are Fluent earbuds, pens, apps, code and phones;
    # cellular bars, braces, glasses, guitars, livephoto (live) and the like match Fluent words
    "airpod": ["earbuds"], "appclip": ["apps"], "applescript": ["code"], "arkit": ["cube"],
    "applepencil": ["pen"], "audio.jack": ["plug", "headphones"], "barometer": ["gauge"],
    "beziercurve": ["bezier", "curve", "pen"], "candybarphone": ["phone"], "flipphone": ["phone"],
    "cellularbars": ["cellular", "data"], "chandelier": ["lightbulb", "light"],
    "curlybraces": ["braces"], "dehumidifier": ["drop", "humidity"], "deskview": ["desk", "camera"],
    "esim": ["sim"], "eyeglasses": ["glasses"], "eyes": ["eye"], "firewall": ["shield", "fire"],
    "greetingcard": ["mail", "card"], "guitars": ["guitar"], "hands.clap": ["hand", "emoji"],
    "heater": ["fire", "temperature"], "ivfluid": ["drop", "medical"], "inhaler": ["pill", "medical"],
    "lightswitch": ["toggle"], "livephoto": ["live", "image"],
    # batch 11: power keys and outlets are Fluent power and plug; Apple and console logos are games;
    # math roots are math symbols; Swift is code; a vial is a beaker; Xserve is a server
    "magsafe": ["battery"], "mecca": ["building", "mosque"],
    "movieclapper": ["movies", "filmstrip", "video"], "opticid": ["eye", "scan"],
    "playstation": ["games"], "xbox": ["xbox", "games"], "poweroff": ["power"],
    "poweron": ["power"], "powersleep": ["power", "sleep"], "poweroutlet": ["plug", "power"],
    "pyramid": ["triangle", "shapes"], "quotelevel": ["text", "quote"], "radicand": ["math"],
    "squareroot": ["math"], "rugbyball": ["sport", "american", "football"],
    "shareplay": ["people", "share"], "studentdesk": ["desk"], "swatchpalette": ["color"],
    "swift": ["code"], "swiftdata": ["code", "database"], "tirepressure": ["vehicle", "gauge"],
    "tshirt": ["shirt"], "tuningfork": ["music"], "vial": ["beaker"], "xserve": ["server"],
    "sensor": ["radar"], "suspension": ["vehicle", "car"], "metronome": ["music"],
    "warninglight": ["warning"], "parkinglight": ["vehicle", "car", "parking"],
    "videoprojector": ["projection", "screen"],
    "cloud.bolt": ["thunderstorm"], "cloud.sun": ["partly", "cloudy", "day"],
    "cloud.moon": ["partly", "cloudy", "night"], "sun": ["sunny"], "snow": ["snow", "snowflake"],
    "exclamationmark": ["error", "warning", "alert"], "questionmark": ["question"],
}

# Words after circle./square. that modify the shape rather than name a thing inside it.
ENCLOSED_MODIFIERS = DROP | STOP | {"filled", "dashed", "dotted", "lefthalf", "righthalf", "tophalf",
                                    "bottomhalf", "bottomrighthalf", "slash", "fill"}

# batch 7: SF's currency signs. Fluent draws money in general (money, coin_stack, ...) and only
# dollar, euro and rupee by name, so every other currency gets the general words.
CURRENCY_SIGNS = (
    "australiandollarsign", "australsign", "bahtsign", "bitcoinsign", "brazilianrealsign", "cedisign",
    "centsign", "chineseyuanrenminbisign", "coloncurrencysign", "cruzeirosign", "danishkronesign",
    "dollarsign", "dongsign", "eurosign", "eurozonesign", "florinsign", "francsign", "guaranisign",
    "hryvniasign", "indianrupeesign", "kipsign", "larisign", "lirasign", "malaysianringgitsign",
    "manatsign", "millsign", "nairasign", "norwegiankronesign", "peruviansolessign", "pesetasign",
    "pesosign", "polishzlotysign", "rublesign", "rupeesign", "shekelsign", "singaporedollarsign",
    "sterlingsign", "swedishkronasign", "tengesign", "tugriksign", "turkishlirasign", "wonsign",
    "yensign")
for _sign in CURRENCY_SIGNS:
    _words = ["currency", "money", "coin"]
    for _known in ("dollar", "euro", "rupee"):
        if _known in _sign:
            _words.append(_known)
    FLUENT_SEED.setdefault(_sign, _words)
FLUENT_SEED.setdefault("degreesign", ["temperature", "degree"])
FLUENT_SEED.setdefault("hazardsign", ["warning"])
FLUENT_SEED.setdefault("nosign", ["prohibited"])
FLUENT_SEED.setdefault("numbersign", ["number", "symbol"])
FLUENT_SEED.setdefault("parkingsign", ["parking"])
FLUENT_SEED.setdefault("wrongwaysign", ["prohibited"])
FLUENT_SEED.setdefault("yieldsign", ["warning"])
FLUENT_SEED.setdefault("ring", ["circle"])

# SF words that say nothing about a Fluent drawing.
FLUENT_DROP = {"trianglehead", "compact", "filled", "gen1", "gen2", "gen3", "homebutton", "crop"}

# Multi-word seed phrases checked against the dotted base before single tokens.
PHRASES = sorted([k for k in SEED if "." in k], key=lambda s: -s.count("."))
FLUENT_PHRASES = sorted([k for k in FLUENT_SEED if "." in k], key=lambda s: -s.count("."))
FLUENT_META = os.path.join(render.BUILD_DIR, "fluent-meta", "assets")


def normalize(sf):
    toks = [t for t in sf.split(".") if t]
    flags = {
        "fill": "fill" in toks,
        "off": "slash" in toks,
        "enclosed": any(t in ("circle", "square", "rectangle") for t in toks),
    }
    concept = [t for t in toks if t not in DROP and t not in STOP]
    return toks, concept, flags


def expand(sf, concept, target="material"):
    seed, phrases = (FLUENT_SEED, FLUENT_PHRASES) if target == "fluent" else (SEED, PHRASES)
    if target == "fluent":
        concept = [t for t in concept if t not in FLUENT_DROP]
    terms = set(concept)
    # dotted-phrase seeds (longest first)
    for ph in phrases:
        if ("." + sf + ".").find("." + ph + ".") >= 0 or sf == ph or sf.startswith(ph + "."):
            terms.update(seed[ph])
    # per-token seeds
    for t in concept:
        terms.update(seed.get(t, []))
    # split any multi-word terms into words too (tags are indexed by word)
    out = set()
    for t in terms:
        out.add(t)
        out.update(t.split())
    return {t for t in out if len(t) > 1}


def load_fluent_meta():
    """Fluent keywords from Microsoft's per-icon assets/<Icon Name>/metadata.json ("metaphor" list).
    Fluent has no popularity, so the tiebreak prefers the shorter (plainer) name."""
    if not os.path.isdir(FLUENT_META):
        sys.exit("Fluent metadata missing: %s\n  fetch it with a shallow sparse clone of "
                 "github.com/microsoft/fluentui-system-icons (only assets/*/metadata.json) into "
                 "build/fluent-meta" % FLUENT_META)
    tag_index, names = {}, set()
    for folder in os.listdir(FLUENT_META):
        path = os.path.join(FLUENT_META, folder, "metadata.json")
        if not os.path.exists(path):
            continue
        try:
            meta = json.load(open(path))
        except ValueError:
            continue
        name = meta.get("name", folder).lower().replace(" ", "_")
        names.add(name)
        for tag in meta.get("metaphor") or []:
            tl = tag.lower()
            for key in (tl, *tl.split()):
                tag_index.setdefault(key, set()).add(name)
    pop = {n: 1.0 / len(n) for n in renderable("fluent") | names}
    return pop, 1.0, tag_index


def load_meta(target="material"):
    if target == "fluent":
        return load_fluent_meta()
    p = os.path.join(render.REPO, "material", "material_symbols_metadata.json")
    icons = json.load(open(p))["icons"]
    pop = {ic["name"]: ic.get("popularity", 0) for ic in icons}
    maxpop = max(pop.values()) if pop else 1
    tag_index = {}
    for ic in icons:
        for tag in ic.get("tags", []):
            tl = tag.lower()
            for key in (tl, *tl.split()):
                tag_index.setdefault(key, set()).add(ic["name"])
    return pop, maxpop, tag_index


def renderable(target="material", filled=False):
    """Names the target font can draw. For Fluent, filled=True gives the names that have a filled
    face (a .fill SF row may only pick those); Material fills any name through its FILL axis."""
    if target == "fluent":
        cp = os.path.join(render.FLUENT_SET, "fluent-%s.codepoints" % ("filled" if filled else "regular"))
    else:
        cp = os.path.join(render.REPO, "material", "MaterialSymbols%s.codepoints" % STYLE)
    return set(l.split()[0] for l in open(cp) if l.split())


def ranked_for(sf, pop, maxpop, tag_index, ok, target="material", extra=None):
    """Full ranked [(name, score), ...] candidate list (highest score first).

    `terms` is the expanded concept query; carried out so the tier logic can
    reuse it without recomputing. `extra` is a second-pass query (the scorer's
    `kw:` words): its words join the terms, and the object-word rule below is
    lifted, since the scorer may be pointing at a differently named drawing.
    """
    toks, concept, flags = normalize(sf)
    terms = expand(sf, concept, target)
    extra = [w.lower() for w in (extra or []) if len(w) > 1]
    terms |= set(extra)
    obj = set()
    if target == "fluent" and toks:
        # the object word always counts, even one the shared DROP or FLUENT_DROP list treats as a
        # variant (rectangle.*, square.*, circle.* draw that shape; crop.rotate draws a crop)
        obj = expand(toks[0], [toks[0]], target) | ({toks[0]} if len(toks[0]) > 1 else set())
        # circle.grid.3x3, square.split.2x1: the shape may be only the enclosure, so the next word
        # (when it is a thing, not a modifier) is an object word too
        if toks[0] in ("circle", "square") and len(toks) > 1 and toks[1] not in ENCLOSED_MODIFIERS \
                and not toks[1].isdigit():
            obj |= expand(toks[1], [toks[1]], target) | {toks[1]}
        if "portrait" in toks:
            obj.discard("landscape")      # the rectangle seed's landscape is for the plain rectangle
        if "open" in toks and "closed" not in extra:
            obj.discard("closed")         # an open lock is lock_open; lock_closed stays the plain
            terms.discard("closed")       # lock and the fallback for lock.badge.*, lock.ipad, ...
        terms |= obj
        if toks[0].isdigit() and set(toks[1:]) <= ENCLOSED_MODIFIERS | {"alt"}:
            # 4.square: expand() drops one-character words, so the digit itself would be lost;
            # Fluent draws digits as number_circle_<n>. Only a digit in an enclosure: in
            # 1.calendar, 4.lane, 15.arrow.* the digit labels another object, which stays obj
            terms |= {"number", toks[0]}
            obj |= {"number", toks[0]}

    # How many query terms each candidate matches in its tags.
    tag_hits = {}
    for term in terms:
        for name in tag_index.get(term, ()):
            if name in ok:
                tag_hits[name] = tag_hits.get(name, 0) + 1
    # Candidate pool: tag matches + name-token matches.
    pool = set(tag_hits)
    for name in ok:
        if set(name.split("_")) & terms:
            pool.add(name)

    score = {}
    for name in pool:
        ntok = set(name.split("_"))
        overlap = len(ntok & terms)                      # name token == concept
        exact = 1 if (name in terms or                   # whole name == concept
                      name.replace("_", " ") in terms) else 0  # (underscore==space)
        s = 8000 * exact + 5000 * overlap + 1000 * tag_hits.get(name, 0)
        s += pop.get(name, 0) / (maxpop + 1.0)           # popularity: tiebreak only
        score[name] = s

    if flags["off"]:                                     # ".slash" -> *_off
        for t in terms:
            cand = t.replace(" ", "_") + "_off"
            if cand in ok:
                score[cand] = score.get(cand, 0) + 20000
        for n in list(score):
            if n.endswith("_off") and (set(n[:-4].split("_")) & terms):
                score[n] += 8000
    if target == "fluent":
        # Fluent spells out each variant (arrow_up, arrow_up_left, arrow_circle_up, ...), so a name
        # word the SF name does not ask for is a different drawing: rank it down. The SF name's own
        # enclosure (circle, square) counts as asked for, and a name that has it ranks up.
        enclosure = {t for t in toks if t in ("circle", "square")}
        # The SF name's first word is the object drawn (arrow, chevron, figure); a name that
        # matches only a modifier (`line`, `next`) is not a candidate for it (obj, from above).
        obj_tagged = set().union(*(tag_index.get(t, set()) for t in obj)) if obj else set()
        for n in list(score):
            ntok = set(n.split("_"))
            score[n] -= 1500 * len(ntok - terms - enclosure - {"off"})
            score[n] += 6000 * len(ntok & enclosure)
            score[n] += 3000 * len(ntok & set(extra))
            if obj and not extra and not (ntok & obj) and n not in obj_tagged:
                score[n] -= 20000
    elif flags["enclosed"]:                              # ".circle"/".square"
        for n in list(score):
            if n.endswith("_circle") or n in ("cancel", "pending", "account_circle"):
                score[n] += 6000

    ranked = sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))
    return ranked, terms


# Margin (in score units; one name-token overlap == 5000) by which the top
# candidate must beat the runner-up to count as an unambiguous "strong" match.
STRONG_MARGIN = 5000


def tier_for(ranked, terms):
    """Classify an icon by how confidently the script resolved it.

    strong    - top name is fully explained by the concept (every name token is
                a query term) AND it clears the runner-up by STRONG_MARGIN. These
                only need a glance-confirm, so they get a dense 2-up layout.
    ambiguous - has candidates but the top one is contested (e.g. house vs home,
                both exact-name matches) -> full row, careful visual scoring.
    none      - no candidate at all -> flagged, not rendered.
    """
    if not ranked:
        return "none"
    (top, s0) = ranked[0]
    s1 = ranked[1][1] if len(ranked) > 1 else 0.0
    subset = set(top.split("_")) <= terms          # name says nothing extra
    if subset and (s0 - s1) >= STRONG_MARGIN:
        return "strong"
    return "ambiguous"


def candidates_for(sf, pop, maxpop, tag_index, ok, target="material"):
    ranked, _ = ranked_for(sf, pop, maxpop, tag_index, ok, target)
    return [n for n, _ in ranked[:MAX_CANDS]]


def is_filled(sf, target="material"):
    """Whether an SF name draws its filled variant. Material keeps its original rule (a `.fill`
    suffix); for Fluent a `fill` word anywhere counts (rectangle.fill.badge.minus is filled)."""
    if target == "fluent":
        return "fill" in sf.split(".")
    return sf.endswith(".fill")


def ok_for(sf, target, ok, ok_filled):
    """The renderable set a given SF row may pick from (Fluent filled rows: filled faces only)."""
    return ok_filled if (target == "fluent" and is_filled(sf, target)) else ok


def gen_for_names(names, target="material"):
    pop, maxpop, tag_index = load_meta(target)
    ok, ok_filled = renderable(target), renderable(target, filled=True)
    out = []
    for sf in names:
        out.append({
            "sf": sf,
            "fill": is_filled(sf, target),
            "candidates": candidates_for(sf, pop, maxpop, tag_index, ok_for(sf, target, ok, ok_filled),
                                         target),
        })
    return out


def validate_against_pilot():
    pop, maxpop, tag_index = load_meta()
    ok = renderable()
    mp = json.load(open(os.path.join(render.OUT_DIR, "sf_to_material.json")))["map"]
    hit = miss = 0
    misses = []
    for sf, e in mp.items():
        chosen = e["material"]
        if not chosen:
            continue
        cands = candidates_for(sf, pop, maxpop, tag_index, ok)
        if chosen in cands:
            hit += 1
        else:
            miss += 1
            misses.append((sf, chosen, cands))
    total = hit + miss
    print("recall: %d/%d = %.1f%%" % (hit, total, 100.0 * hit / total))
    for sf, chosen, cands in misses:
        print("  MISS %-34s want %-26s got %s" % (sf, chosen, cands))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--validate":
        validate_against_pilot()
    elif len([a for a in sys.argv[1:] if not a.startswith("--")]) > 0:
        names_file = [a for a in sys.argv[1:] if not a.startswith("--")][0]
        names = [l.strip() for l in open(names_file) if l.strip()]
        import targets                    # validates --target (a typo must not fall back to Material)
        target = targets.from_argv()["name"]
        json.dump(gen_for_names(names, target), sys.stdout, indent=2)
    else:
        print(__doc__)
