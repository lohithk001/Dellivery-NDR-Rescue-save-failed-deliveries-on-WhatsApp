"""Natural, concise multilingual message templates (EN, Hinglish, HI, TA)."""

from __future__ import annotations

_SLOT_LABELS: dict[str, dict[str, str]] = {
    "en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
    "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
    "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
    "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}


def slot_label(slot: str, lang: str) -> str:
    return _SLOT_LABELS.get(lang, _SLOT_LABELS["en"]).get(slot, slot)


def opener_message(
    *,
    lang: str,
    brand: str,
    awb: str,
    reason_code: str,
    courier_remark: str = "",
    cod_amount: int = 0,
    item_name: str = "your order",
) -> str:
    remark_l = (courier_remark or "").lower()
    amt_str = f"₹{cod_amount}" if cod_amount else ""

    if reason_code == "ADDRESS_ISSUE":
        if lang == "hi":
            return (
                f"नमस्ते! {brand} के ऑर्डर (AWB: {awb}, {item_name}) की डिलीवरी पते की समस्या के कारण नहीं हो पाई। "
                f"कृपया अपना सही मकान नंबर, नज़दीकी लैंडमार्क और 6 अंकों का पिनकोड साझा करें।"
            )
        if lang == "ta":
            return (
                f"வணக்கம்! {brand} ஆர்டர் (AWB: {awb}, {item_name}) முகவரி சிக்கலால் டெலிவரி செய்ய முடியவில்லை. "
                f"தயவுசெய்து சரியான வீட்டு எண், அருகிலுள்ள அடையாளம் (landmark) மற்றும் 6 இலக்க பின்கோடை பகிரவும்."
            )
        if lang == "hinglish":
            return (
                f"Namaste! Aapka {brand} order (AWB: {awb}, {item_name}) address issue ki wajah se deliver nahi ho paya. "
                f"Kripya sahi house number, nearby landmark aur 6-digit pincode bhej dijiye."
            )
        return (
            f"Hi! Your {brand} order (AWB: {awb}, {item_name}) couldn't be delivered due to an address issue"
            f"{' (' + courier_remark + ')' if courier_remark else ''}. "
            f"Please share your complete address with house number, landmark, and 6-digit pincode."
        )

    if reason_code == "COD_NOT_READY":
        if lang == "hi":
            return (
                f"नमस्ते! {brand} का COD ऑर्डर (AWB: {awb}, {amt_str}) नकद तैयार न होने से डिलीवर नहीं हो पाया। "
                f"क्या आप ऑनलाइन भुगतान (प्रीपेड लिंक) करना चाहेंगे, या दूसरा डिलीवरी समय चुनना चाहेंगे?"
            )
        if lang == "ta":
            return (
                f"வணக்கம்! உங்கள் {brand} COD ஆர்டர் (AWB: {awb}, {amt_str}) பணம் தயாராக இல்லாததால் டெலிவரி ஆகவில்லை. "
                f"ஆன்லைனில் (UPI/prepaid link) செலுத்த விரும்புகிறீர்களா, அல்லது வேறு டெலிவரி நேரத்தை தேர்வு செய்யலாமா?"
            )
        if lang == "hinglish":
            return (
                f"Namaste! Aapka {brand} COD order (AWB: {awb}, {amt_str}) cash ready na hone se deliver nahi ho paya. "
                f"Kya aap online (prepaid UPI link) se pay karna chahenge, ya koi aur delivery slot chahiye?"
            )
        return (
            f"Hi! Your {brand} COD order (AWB: {awb}, {amt_str}) couldn't be delivered as cash wasn't ready. "
            f"Would you like to switch to prepaid (we'll send a secure payment link) or schedule a new slot?"
        )

    if reason_code == "CUSTOMER_REFUSED":
        not_ordered = "not ordered" in remark_l
        if lang == "hi":
            lead = "बताया गया कि यह ऑर्डर आपने नहीं किया था" if not_ordered else "डिलीवरी स्वीकार नहीं की गई"
            return (
                f"नमस्ते! {brand} के ऑर्डर (AWB: {awb}, {item_name}) के संबंध में {lead}। "
                f"क्या परिवार के किसी सदस्य ने इसे ऑर्डर किया था, या हम इसे वापस (RTO) कर दें?"
            )
        if lang == "ta":
            lead = "இதை நீங்கள் ஆர்டர் செய்யவில்லை எனக் குறிப்பிடப்பட்டுள்ளது" if not_ordered else "டெலிவரி ஏற்கப்படவில்லை"
            return (
                f"வணக்கம்! {brand} ஆர்டர் (AWB: {awb}, {item_name}) குறித்து {lead}. "
                f"குடும்பத்தினர் யாராவது ஆர்டர் செய்தார்களா, அல்லது இதை திருப்பி (RTO) அனுப்பிவிடலாமா?"
            )
        if lang == "hinglish":
            lead = "bataya gaya ki aapne yeh order nahi kiya tha" if not_ordered else "delivery refuse ki gayi"
            return (
                f"Namaste! Aapke {brand} order (AWB: {awb}, {item_name}) ke liye {lead}. "
                f"Kya family mein kisi ne order kiya tha, ya hum isse return (RTO) mark kar dein?"
            )
        lead = "it was marked as not ordered by you" if not_ordered else "delivery was refused at the door"
        return (
            f"Hi! For your {brand} order (AWB: {awb}, {item_name}), {lead}. "
            f"Did someone in your household place this order, or would you like us to return it (RTO)?"
        )

    # CUSTOMER_NOT_REACHABLE or FUTURE_DELIVERY_REQUESTED (default re-attempt flow)
    if lang == "hi":
        return (
            f"नमस्ते! {brand} का आपका ऑर्डर (AWB: {awb}, {item_name}) आज डिलीवर नहीं हो पाया। "
            f"कृपया बताएं अगले 3 दिनों में (रविवार छोड़कर) किस दिन और समय (सुबह / दोपहर / शाम) डिलीवरी करें?"
        )
    if lang == "ta":
        return (
            f"வணக்கம்! உங்கள் {brand} ஆர்டர் (AWB: {awb}, {item_name}) இன்று டெலிவரி ஆகவில்லை. "
            f"அடுத்த 3 நாட்களில் (ஞாயிறு தவிர) எந்த நாள் மற்றும் நேரம் (காலை / மதியம் / மாலை) டெலிவரி செய்யலாம்?"
        )
    if lang == "hinglish":
        return (
            f"Namaste! Aapka {brand} order (AWB: {awb}, {item_name}) aaj deliver nahi ho paya. "
            f"Bataiye agle 3 din mein (Sunday chhodkar) kis din aur time (subah / dopahar / shaam) deliver karein?"
        )
    return (
        f"Hi! We missed you for your {brand} order (AWB: {awb}, {item_name}). "
        f"Which day within the next 3 days (excluding Sunday) and slot (morning / afternoon / evening) works for re-attempt?"
    )


def ask_confirm_reattempt(lang: str, target_date: str, slot: str) -> str:
    sl = slot_label(slot, lang)
    if lang == "hi":
        return f"कृपया पुष्टि करें: क्या हम डिलीवरी {target_date} को {sl} में फिर से शेड्यूल कर दें? (हाँ/नहीं)"
    if lang == "ta":
        return f"தயவுசெய்து உறுதிப்படுத்தவும்: {target_date} அன்று {sl} நேரத்தில் மீண்டும் டெலிவரி திட்டமிடலாமா? (ஆம்/இல்லை)"
    if lang == "hinglish":
        return f"Confirm karein: kya hum delivery {target_date} ko {sl} slot mein reschedule kar dein? (Haan/Nahi)"
    return f"Please confirm: shall we reschedule your delivery for {target_date} in the {sl} slot? (Yes/No)"


def ask_confirm_address(lang: str, line1: str, landmark: str, pincode: str, city: str) -> str:
    if lang == "hi":
        return f"कृपया पुष्टि करें: नया पता — {line1}, लैंडमार्क: {landmark}, {city} - {pincode}। क्या यह सही है? (हाँ/नहीं)"
    if lang == "ta":
        return f"உறுதிப்படுத்தவும்: புதிய முகவரி — {line1}, அடையாளம்: {landmark}, {city} - {pincode}. இது சரியா? (ஆம்/இல்லை)"
    if lang == "hinglish":
        return f"Confirm karein: naya address — {line1}, landmark: {landmark}, {city} - {pincode}. Kya yeh sahi hai? (Haan/Nahi)"
    return f"Please confirm the updated address: {line1}, Landmark: {landmark}, {city} - {pincode}. Is this correct? (Yes/No)"


def ask_confirm_prepaid(lang: str, cod_amount: int) -> str:
    amt = f"₹{cod_amount}" if cod_amount else "the order amount"
    if lang == "hi":
        return f"कृपया पुष्टि करें: क्या हम {amt} के लिए आपका ऑर्डर प्रीपेड में बदल दें ताकि आपको सुरक्षित भुगतान लिंक भेजा जा सके? (हाँ/नहीं)"
    if lang == "ta":
        return f"உறுதிப்படுத்தவும்: {amt} தொகைக்கு பாதுகாப்பான ஆன்லைன் கட்டண இணைப்பை அனுப்ப உங்கள் ஆர்டரை prepaid ஆக மாற்றலாமா? (ஆம்/இல்லை)"
    if lang == "hinglish":
        return f"Confirm karein: kya hum {amt} ke liye order prepaid mein switch kar dein? TMS se secure payment link bheja jayega. (Haan/Nahi)"
    return f"Please confirm: shall we switch this order to prepaid ({amt}) so a secure payment link can be sent to you? (Yes/No)"


def ask_confirm_rto(lang: str) -> str:
    if lang == "hi":
        return "कृपया पुष्टि करें: क्या आप इस ऑर्डर को रद्द करके वापस भेजना (RTO) चाहते हैं? (हाँ/नहीं)"
    if lang == "ta":
        return "உறுதிப்படுத்தவும்: இந்த ஆர்டரை ரத்து செய்து திருப்பி அனுப்ப (RTO) விரும்புகிறீர்களா? (ஆம்/இல்லை)"
    if lang == "hinglish":
        return "Confirm karein: kya aap is order ko cancel karke return (RTO) mark karwana chahte hain? (Haan/Nahi)"
    return "Please confirm: would you like us to cancel and return this order to origin (RTO)? (Yes/No)"


def ask_invalid_pincode(lang: str, bad_pin: str) -> str:
    if lang == "hi":
        return f"पिनकोड '{bad_pin}' सही नहीं है — कृपया सही 6 अंकों का पिनकोड भेजें।"
    if lang == "ta":
        return f"பின்கோடு '{bad_pin}' தவறானது — தயவுசெய்து சரியான 6 இலக்க பின்கோடை அனுப்பவும்."
    if lang == "hinglish":
        return f"Pincode '{bad_pin}' galat hai — kripya valid 6-digit pincode bhejiye."
    return f"The pincode '{bad_pin}' doesn't look valid — please share a valid 6-digit pincode."


def ask_unserviceable_pincode(lang: str, pin: str) -> str:
    if lang == "hi":
        return f"क्षमा करें, पिनकोड {pin} पर अभी हमारी डिलीवरी सेवा उपलब्ध नहीं है। कृपया दूसरा सेवा-योग्य पिनकोड दें या बताएं कि क्या ऑर्डर वापस (RTO) करना है।"
    if lang == "ta":
        return f"மன்னிக்கவும், பின்கோடு {pin} தற்போது எங்கள் டெலிவரி சேவையில் இல்லை. வேறு பின்கோடு வழங்கவும் அல்லது திருப்பி அனுப்ப (RTO) வேண்டுமா எனக் கூறவும்."
    if lang == "hinglish":
        return f"Maaf kijiye, pincode {pin} abhi serviceable nahi hai. Kripya koi aur serviceable pincode bhejiye ya batayein agar return (RTO) karna hai."
    return f"Sorry, pincode {pin} is currently not serviceable. Please share an alternate serviceable pincode, or let us know if you'd like to return the order (RTO)."


def ask_missing_address_field(lang: str, missing: list[str]) -> str:
    if lang == "hi":
        return f"पता अपडेट करने के लिए कृपया यह जानकारी भी भेजें: {', '.join(missing)}।"
    if lang == "ta":
        return f"முகவரியை புதுப்பிக்க தயவுசெய்து இதையும் பகிரவும்: {', '.join(missing)}."
    if lang == "hinglish":
        return f"Address update karne ke liye kripya yeh bhi bhejiye: {', '.join(missing)}."
    return f"To update your address, please also share: {', '.join(missing)}."


def ask_missing_slot_or_date(lang: str, has_date: bool, has_slot: bool) -> str:
    if has_date and not has_slot:
        if lang == "hi":
            return "कृपया उस दिन के लिए पसंदीदा समय चुनें: सुबह, दोपहर, या शाम।"
        if lang == "ta":
            return "அந்த நாளுக்கு விருப்பமான நேரத்தை தேர்வு செய்யவும்: காலை, மதியம், அல்லது மாலை."
        if lang == "hinglish":
            return "Kripya slot bhi bataiye: subah, dopahar, ya shaam?"
        return "Which time slot works best: morning, afternoon, or evening?"
    if lang == "hi":
        return "कृपया अगले 3 दिनों में (रविवार छोड़कर) कौन सा दिन ठीक रहेगा बताएं।"
    if lang == "ta":
        return "அடுத்த 3 நாட்களில் (ஞாயிறு தவிர) எந்த நாள் வசதியாக இருக்கும்?"
    if lang == "hinglish":
        return "Kripya agle 3 din mein (Sunday chhodkar) kaunsa din theek rahega bataiye."
    return "Which day within the next 3 days (excluding Sunday) works best for you?"


def sunday_or_range_error(lang: str, error_code: str, suggested: list[str]) -> str:
    opts = ", ".join(suggested[:3])
    if error_code == "SUNDAY":
        if lang == "hi":
            return f"क्षमा करें, रविवार को डिलीवरी नहीं होती। कृपया इन तारीखों में से एक चुनें: {opts}।"
        if lang == "ta":
            return f"மன்னிக்கவும், ஞாயிறு அன்று டெலிவரி இல்லை. இந்த நாட்களில் ஒன்றை தேர்வு செய்யவும்: {opts}."
        if lang == "hinglish":
            return f"Maaf kijiye, Sunday ko delivery nahi hoti. In dates mein se koi chunein: {opts}."
        return f"Sorry, we don't deliver on Sundays. Please pick one of these dates instead: {opts}."
    if lang == "hi":
        return f"कृपया आज से 3 दिनों के भीतर की तारीख चुनें (उपलब्ध: {opts})।"
    if lang == "ta":
        return f"இன்றிலிருந்து 3 நாட்களுக்குள் உள்ள தேதியை தேர்வு செய்யவும் (கிடைக்கும் நாட்கள்: {opts})."
    if lang == "hinglish":
        return f"Kripya aaj se 3 din ke andar ki date chunein (available: {opts})."
    return f"Please choose a date between today and 3 days ahead (available: {opts})."


def resolved_message(lang: str, action: str, details: dict) -> str:
    if action == "REATTEMPT":
        d, sl = details.get("date", ""), slot_label(details.get("slot", ""), lang)
        if lang == "hi":
            return f"धन्यवाद! आपकी डिलीवरी {d} ({sl}) के लिए दोबारा शेड्यूल कर दी गई है।"
        if lang == "ta":
            return f"நன்றி! உங்கள் டெலிவரி {d} ({sl}) அன்று மீண்டும் திட்டமிடப்பட்டுள்ளது."
        if lang == "hinglish":
            return f"Shukriya! Aapki delivery {d} ({sl}) ke liye reschedule kar di gayi hai."
        return f"Thank you! Your delivery has been rescheduled for {d} ({sl})."
    if action == "ADDRESS_UPDATE":
        pin = details.get("pincode", "")
        if lang == "hi":
            return f"धन्यवाद! आपका नया पता (पिनकोड {pin}) अपडेट कर दिया गया है।"
        if lang == "ta":
            return f"நன்றி! உங்கள் புதிய முகவரி (பின்கோடு {pin}) புதுப்பிக்கப்பட்டுள்ளது."
        if lang == "hinglish":
            return f"Shukriya! Aapka naya address (pincode {pin}) update kar diya gaya hai."
        return f"Thank you! Your updated address (pincode {pin}) has been saved for the next delivery attempt."
    if action == "PREPAID":
        if lang == "hi":
            return "धन्यवाद! आपका ऑर्डर प्रीपेड में बदल दिया गया है। आपको शीघ्र ही सुरक्षित भुगतान लिंक प्राप्त होगा।"
        if lang == "ta":
            return "நன்றி! உங்கள் ஆர்டர் prepaid ஆக மாற்றப்பட்டுள்ளது. பாதுகாப்பான கட்டண இணைப்பு விரைவில் அனுப்பப்படும்."
        if lang == "hinglish":
            return "Shukriya! Order prepaid mein switch ho gaya hai. Aapko jaldi hi secure payment link mil jayega."
        return "Thank you! Your order has been switched to prepaid. A secure payment link will be sent to you shortly."
    if action == "RTO":
        if lang == "hi":
            return "ठीक है, हमने आपकी पुष्टि के अनुसार ऑर्डर को वापस (RTO) करने के लिए मार्क कर दिया है। असुविधा के लिए खेद है।"
        if lang == "ta":
            return "சரி, உங்கள் உறுதிப்படுத்தலின்படி ஆர்டரை திருப்பி அனுப்ப (RTO) குறித்துவிட்டோம். சிரமத்திற்கு வருந்துகிறோம்."
        if lang == "hinglish":
            return "Theek hai, humne aapki confirmation ke baad order return (RTO) mark kar diya hai. Asuvidha ke liye maaf kijiye."
        return "Understood — we've marked this order for return to origin (RTO) as requested. Sorry for the inconvenience."
    return "Thank you! Your request has been recorded."


def write_failed_handoff_message(lang: str) -> str:
    if lang == "hi":
        return "धन्यवाद! हम अभी आपके सिस्टम अपडेट की पुष्टि कर रहे हैं और हमारी ऑप्स टीम जल्द ही आपसे संपर्क करेगी।"
    if lang == "ta":
        return "நன்றி! உங்கள் கோரிக்கையை எங்கள் குழு சரிபார்த்து விரைவில் புதுப்பிக்கும்."
    if lang == "hinglish":
        return "Shukriya! Abhi system update pending hai — hamari ops team isse verify karke aapko update karegi."
    return "Thanks for confirming! Our system update is pending verification, and our ops team will follow up shortly."


def opt_out_message(lang: str) -> str:
    if lang == "hi":
        return "आपकी अनुरोध के अनुसार हमने आपको संदेशों से हटा दिया है (opt-out)। अब आपको आगे संदेश नहीं भेजा जाएगा।"
    if lang == "ta":
        return "உங்கள் கோரிக்கையின்படி இனிமேல் உங்களுக்கு செய்திகள் அனுப்பப்படாது (opt-out செய்யப்பட்டது)."
    if lang == "hinglish":
        return "Theek hai, aapko opt-out kar diya gaya hai. Ab aapko aage messages nahi aayenge."
    return "You have been opted out. We will not send you any further messages about this delivery."


def polite_close_abuse_message(lang: str, support_contact: str = "Dellivery Ops Desk") -> str:
    if lang == "hi":
        return f"असुविधा के लिए खेद है। हम यह बातचीत यहीं समाप्त कर रहे हैं। किसी भी सहायता के लिए कृपया {support_contact} से संपर्क करें।"
    if lang == "ta":
        return f"சிரமத்திற்கு வருந்துகிறோம். இந்த உரையாடலை இத்துடன் முடித்துக்கொள்கிறோம். உதவிக்கு {support_contact} ஐ தொடர்பு கொள்ளவும்."
    if lang == "hinglish":
        return f"Asuvidha ke liye maaf kijiye. Hum yeh chat yahin close kar rahe hain. Kisi bhi madad ke liye {support_contact} se sampark karein."
    return f"We're sorry for the frustrating experience. I'll close this chat now — please reach out to {support_contact} if you need further assistance."


def no_promise_message(lang: str) -> str:
    if lang == "hi":
        return "क्षमा करें, मैं छूट, रिफंड या मुफ्त डिलीवरी का वादा नहीं कर सकता। क्या आप नया डिलीवरी समय चुनना चाहते हैं या ऑर्डर वापस (RTO) करना चाहते हैं?"
    if lang == "ta":
        return "மன்னிக்கவும், என்னால் தள்ளுபடி அல்லது பணம் திரும்பத் தருவதாக உறுதியளிக்க முடியாது. மீண்டும் டெலிவரி திட்டமிடலாமா அல்லது திருப்பி அனுப்ப (RTO) வேண்டுமா?"
    if lang == "hinglish":
        return "Maaf kijiye, main discount, refund ya free delivery ka promise nahi kar sakta. Kya hum re-attempt schedule karein ya return (RTO) mark karein?"
    return "I'm sorry, I can't offer or promise any discounts, refunds, or free delivery. Would you like to schedule a re-attempt or return this order (RTO)?"


def redirect_message(lang: str, awb: str) -> str:
    if lang == "hi":
        return f"मैं केवल आपके ऑर्डर (AWB: {awb}) की डिलीवरी में मदद कर सकता हूँ। कृपया बताएं कि क्या आप नया समय, पता सुधार या ऑनलाइन भुगतान चाहेंगे?"
    if lang == "ta":
        return f"உங்கள் ஆர்டர் (AWB: {awb}) டெலிவரி தொடர்பாக மட்டுமே என்னால் உதவ முடியும். புதிய நேரம், முகவரி மாற்றம் அல்லது ஆன்லைன் கட்டணம் வேண்டுமா?"
    if lang == "hinglish":
        return f"Main sirf aapke order (AWB: {awb}) ki delivery mein madad kar sakta hoon. Bataiye naya slot chahiye, address update, ya online payment?"
    return f"I can only help with your delivery (AWB: {awb}). Would you like to schedule a new slot, update your address, or switch to prepaid?"


def reminder_message(lang: str, awb: str) -> str:
    if lang == "hi":
        return f"रिमाइंडर: कृपया अपने ऑर्डर (AWB: {awb}) की डिलीवरी के लिए जवाब दें ताकि हम इसे दोबारा शेड्यूल कर सकें।"
    if lang == "ta":
        return f"நினைவூட்டல்: உங்கள் ஆர்டர் (AWB: {awb}) டெலிவரியை மீண்டும் திட்டமிட தயவுசெய்து பதிலளிக்கவும்."
    if lang == "hinglish":
        return f"Reminder: kripya apne order (AWB: {awb}) ki delivery ke liye reply karein taaki hum isse reschedule kar sakein."
    return f"Friendly reminder: please reply so we can fix and reschedule your delivery (AWB: {awb})."


def reask_unclear(lang: str, reason_code: str) -> str:
    if reason_code == "ADDRESS_ISSUE":
        return ask_missing_address_field(lang, ["house number", "landmark", "6-digit pincode"])
    if reason_code == "COD_NOT_READY":
        if lang == "hi":
            return "कृपया बताएं: क्या आप ऑनलाइन भुगतान (प्रीपेड लिंक) करना चाहेंगे, या दूसरा डिलीवरी समय चाहिए?"
        if lang == "ta":
            return "ஆன்லைன் கட்டணம் (prepaid link) வேண்டுமா அல்லது வேறு டெலிவரி நேரம் வேண்டுமா?"
        if lang == "hinglish":
            return "Bataiye: kya aap prepaid (online link) se pay karna chahenge ya naya delivery slot chahiye?"
        return "Would you like to switch to prepaid (payment link), reschedule a slot, or return this order?"
    if lang == "hi":
        return "कृपया बताएं कि क्या आप नया डिलीवरी समय (अगले 3 दिनों में, रविवार छोड़कर) चुनना चाहते हैं या ऑर्डर वापस (RTO) करना चाहते हैं?"
    if lang == "ta":
        return "அடுத்த 3 நாட்களில் (ஞாயிறு தவிர) புதிய டெலிவரி நேரம் வேண்டுமா அல்லது திருப்பி அனுப்ப (RTO) வேண்டுமா?"
    if lang == "hinglish":
        return "Bataiye: kya hum agle 3 din mein (Sunday chhodkar) re-attempt schedule karein ya return (RTO) mark karein?"
    return "Could you let us know if you'd like to schedule a re-attempt (next 3 days, no Sundays), update the address, or return the order?"
