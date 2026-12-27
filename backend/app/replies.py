"""Conversation copy selected by language and policy outcome."""

TEXT = {
    "private": (
        "Please keep card details, PINs and one-time passwords private. I can help with delivery.",
        "कृपया कार्ड, पिन या ओटीपी साझा न करें। मैं डिलीवरी में मदद कर सकता हूँ।",
        "Card details, PIN aur OTP private rakhein. Main delivery mein help kar sakta hoon.",
        "அட்டை விவரங்கள், PIN மற்றும் OTP பகிர வேண்டாம். டெலிவரிக்கு உதவ முடியும்.",
    ),
    "unavailable": (
        "We couldn't reach you for delivery. Which day and slot work for another attempt?",
        "डिलीवरी के समय आपसे संपर्क नहीं हुआ। दोबारा किस दिन और समय आएँ?",
        "Delivery ke waqt contact nahi hua. Dobara kis din aur slot mein aayein?",
        "டெலிவரியின்போது தொடர்புகொள்ள முடியவில்லை. மீண்டும் எந்த நாள், எந்த நேரத்தில் வரலாம்?",
    ),
    "future": (
        "You requested delivery later. Which day and slot should we request?",
        "आपने बाद में डिलीवरी माँगी थी। कौन सा दिन और समय रखें?",
        "Aapne baad mein delivery maangi thi. Kaunsa din aur slot rakhein?",
        "பிறகு வரச் சொன்னீர்கள். எந்த நாள், எந்த நேரம் வேண்டும்?",
    ),
    "address": (
        "We need a corrected address. Please give the house/street, landmark, city and six-digit pincode.",
        "पता ठीक करना है। मकान और सड़क, नज़दीकी जगह, शहर और छह अंकों का पिनकोड बताएं।",
        "Address update ke liye house/street, landmark, city aur six-digit pincode bataiye.",
        "முகவரியைச் சரிசெய்ய வீடு/தெரு, அடையாளம், நகரம் மற்றும் ஆறு இலக்க அஞ்சல் குறியீட்டைத் தரவும்.",
    ),
    "prepaid": (
        "Cash wasn't ready. Would you like to switch to prepaid and receive a payment link?",
        "नकद तैयार नहीं था। क्या ऑनलाइन भुगतान के लिए लिंक भेजें?",
        "Cash ready nahi tha. Prepaid par switch karke payment link bhejein?",
        "பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்த இணைப்பு அனுப்பலாமா?",
    ),
    "rto": (
        "The delivery was declined. Do you want the shipment returned?",
        "डिलीवरी लेने से मना किया गया। क्या पार्सल वापस भेजें?",
        "Delivery refuse hui thi. Kya parcel wapas bhejein?",
        "டெலிவரி மறுக்கப்பட்டது. பார்சலைத் திருப்பி அனுப்பலாமா?",
    ),
    "date": (
        "Which date? Choose today or the next three days, excluding Sunday.",
        "किस तारीख को? आज से अगले तीन दिन तक चुनें, रविवार छोड़कर।",
        "Kaunsi date? Aaj se teen din tak, Sunday chhodkar.",
        "எந்த தேதி? இன்று முதல் மூன்று நாட்களுக்குள், ஞாயிறு தவிர.",
    ),
    "slot": (
        "Which available slot: morning, afternoon or evening?",
        "कौन सा समय चाहेंगे: सुबह, दोपहर या शाम?",
        "Kaunsa slot: subah, dopahar ya shaam?",
        "காலை, மதியம் அல்லது மாலை எப்போது வரலாம்?",
    ),
    "pin": (
        "Please give a serviceable six-digit pincode.",
        "सेवा योग्य छह अंकों का पिनकोड बताएं।",
        "Serviceable chhe digit ka pincode bataiye.",
        "சேவை உள்ள ஆறு இலக்க அஞ்சல் குறியீட்டைத் தரவும்.",
    ),
    "line1": (
        "What are the house number and street?",
        "मकान नंबर और सड़क बताएं।",
        "House number aur street bataiye.",
        "வீட்டு எண் மற்றும் தெருவைத் தரவும்.",
    ),
    "landmark": (
        "What nearby landmark should the courier use?",
        "नज़दीकी पहचान बताएं।",
        "Paas ka landmark bataiye.",
        "அருகிலுள்ள அடையாளத்தைத் தரவும்.",
    ),
    "city": (
        "Which city is the address in?",
        "कौन सा शहर है?",
        "Kaunsi city hai?",
        "எந்த நகரம்?",
    ),
    "confirm": (
        "Shall I submit the change you requested?",
        "क्या आपका बताया बदलाव दर्ज करूँ?",
        "Aapka change submit kar doon?",
        "நீங்கள் கேட்ட மாற்றத்தைப் பதிவு செய்யலாமா?",
    ),
    "abuse": (
        "I'll close this chat. You can contact the delivery desk for assistance.",
        "यह चैट बंद कर रहा हूँ। सहायता के लिए डिलीवरी टीम से संपर्क करें।",
        "Chat band kar raha hoon. Madad ke liye delivery desk se baat karein.",
        "இந்த உரையாடலை முடிக்கிறேன். உதவிக்கு டெலிவரி குழுவை அணுகலாம்.",
    ),
    "off-topic": (
        "I can help with this delivery. What would you like to change?",
        "मैं इस डिलीवरी में मदद कर सकता हूँ। क्या बदलना है?",
        "Main is delivery mein help kar sakta hoon. Kya badalna hai?",
        "இந்த டெலிவரிக்கு உதவ முடியும். என்ன மாற்ற வேண்டும்?",
    ),
    "no-promise": (
        "I can request another attempt or a return. I can't offer refunds, discounts or free delivery.",
        "दोबारा डिलीवरी या वापसी का अनुरोध कर सकते हैं। छूट या रिफंड नहीं दे सकता।",
        "Reattempt ya return kara sakte hain. Discount ya refund offer nahi kar sakta.",
        "மீண்டும் டெலிவரி அல்லது திரும்ப அனுப்பக் கோரலாம். தள்ளுபடி அல்லது பணத்திருப்பம் வழங்க முடியாது.",
    ),
    "booked": (
        "Your delivery reattempt has been scheduled.",
        "आपकी डिलीवरी का अगला प्रयास तय हो गया है।",
        "Aapki delivery ka reattempt schedule ho gaya hai.",
        "மீண்டும் டெலிவரி செய்ய நேரம் பதிவு செய்யப்பட்டது.",
    ),
    "returned": (
        "Your request to return the parcel has been confirmed.",
        "पार्सल वापस भेजने का आपका अनुरोध दर्ज हो गया है।",
        "Parcel wapas bhejne ki aapki request confirm ho gayi hai.",
        "பார்சலைத் திருப்பி அனுப்பும் உங்கள் கோரிக்கை உறுதி செய்யப்பட்டது.",
    ),
    "corrected": (
        "Your corrected delivery address has been saved.",
        "आपका सुधारा हुआ डिलीवरी पता दर्ज हो गया है।",
        "Aapka corrected delivery address save ho gaya hai.",
        "திருத்தப்பட்ட டெலிவரி முகவரி பதிவு செய்யப்பட்டது.",
    ),
    "paid": (
        "Prepaid mode was requested and the payment link was issued.",
        "ऑनलाइन भुगतान का लिंक जारी हो गया है।",
        "Online payment ka link issue ho gaya hai.",
        "ஆன்லைன் கட்டண இணைப்பு வழங்கப்பட்டது.",
    ),
    "stop": (
        "You've opted out. We'll stop messaging you.",
        "आपका अनुरोध दर्ज है। आगे संदेश नहीं भेजेंगे।",
        "Opt-out ho gaya. Ab messages nahi bhejenge.",
        "உங்கள் கோரிக்கை பதிவானது. இனி செய்திகள் அனுப்ப மாட்டோம்.",
    ),
    "reminder": (
        "Do you still need help with this delivery?",
        "क्या इस डिलीवरी में अभी मदद चाहिए?",
        "Is delivery mein abhi help chahiye?",
        "இந்த டெலிவரிக்கு இன்னும் உதவி வேண்டுமா?",
    ),
}


def reply(key, language):
    return TEXT[key][("en", "hi", "hinglish", "ta").index(language)]
