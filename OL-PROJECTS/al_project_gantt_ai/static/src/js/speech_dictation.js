/** @odoo-module **/

/**
 * Dictado por voz para el cuadro de la pregunta.
 *
 * Usa el reconocimiento de voz del propio navegador (Web Speech API), no al
 * proveedor de IA: el audio lo transcribe el servicio de voz del navegador y
 * a Odoo solo llega el texto, que la persona revisa antes de enviar. Donde el
 * navegador no lo ofrece (p. ej. Firefox), `isDictationSupported()` es falso
 * y el botón del micrófono no se pinta.
 */

function recognitionClass() {
    return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

export function isDictationSupported() {
    return Boolean(recognitionClass());
}

/** «es_PE» (Odoo) → «es-PE» (BCP 47, lo que espera el navegador). */
export function toSpeechLang(lang) {
    return (lang || "es-ES").replace("_", "-");
}

/**
 * Une lo ya escrito con lo dictado, con un solo espacio entre ambos.
 */
export function joinDictation(base, spoken) {
    const left = (base || "").replace(/\s+$/, "");
    const right = (spoken || "").trim();
    if (!left) {
        return right;
    }
    return right ? `${left} ${right}` : left;
}

/**
 * @param {Object} params
 * @param {String} params.lang idioma del usuario en formato de Odoo
 * @param {(text: String) => void} params.onText texto dictado hasta ahora
 *        (definitivo + provisional) desde que se empezó a escuchar
 * @param {(listening: Boolean) => void} params.onState
 * @param {(code: String) => void} params.onError código del navegador
 *        («not-allowed», «no-speech», «audio-capture», «network»…)
 * @returns {{start: Function, stop: Function, isListening: Function}|null}
 */
export function createDictation({ lang, onText, onState, onError }) {
    const Recognition = recognitionClass();
    if (!Recognition) {
        return null;
    }
    let recognition = null;
    let listening = false;

    const setListening = (value) => {
        if (listening !== value) {
            listening = value;
            onState(value);
        }
    };

    return {
        isListening: () => listening,
        start() {
            if (listening) {
                return;
            }
            recognition = new Recognition();
            recognition.lang = toSpeechLang(lang);
            // Sigue escuchando entre frases hasta que la persona lo detiene.
            recognition.continuous = true;
            recognition.interimResults = true;
            recognition.onresult = (event) => {
                let text = "";
                for (const result of event.results) {
                    text += result[0].transcript;
                }
                onText(text);
            };
            recognition.onerror = (event) => {
                // «aborted» es nuestro propio stop(): no es un error.
                if (event.error !== "aborted") {
                    onError(event.error);
                }
            };
            recognition.onend = () => setListening(false);
            try {
                recognition.start();
                setListening(true);
            } catch {
                setListening(false);
                onError("start-failed");
            }
        },
        stop() {
            if (recognition && listening) {
                recognition.stop();
            }
        },
    };
}
