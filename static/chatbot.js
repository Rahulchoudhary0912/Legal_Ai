// Voice recognition setup (with browser check)
let recognition;
try {
    recognition = new (window.SpeechRecognition || window.webkitSpeechRecognition)();
    recognition.continuous = false;
    recognition.lang = 'en-US';
} catch (err) {
    console.warn("SpeechRecognition not supported:", err);
}

const synth = window.speechSynthesis;
let isListening = false;

function startVoiceInput() {
    if (!recognition) return alert("Voice input not supported in this browser.");
    const voiceBtn = document.getElementById('voiceBtn');

    stopSpeech(); // Stop speaking before listening

    if (!isListening) {
        recognition.start();
        isListening = true;
        voiceBtn.classList.add('listening');
        voiceBtn.innerHTML = '<i class="fas fa-stop"></i>';
    } else {
        recognition.stop();
    }
}

function stopSpeech() {
    if (synth.speaking || synth.pending) {
        synth.cancel();
    }
}

function speakText(text) {
    if (!window.speechSynthesis) return;
    stopSpeech(); // Ensure no overlap
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 1;
    utterance.pitch = 1;
    synth.speak(utterance);
}

if (recognition) {
    recognition.onresult = function(event) {
        const text = event.results[0][0].transcript;
        document.getElementById('userInput').value = text;
        sendMessage();
    };

    recognition.onend = function() {
        isListening = false;
        const voiceBtn = document.getElementById('voiceBtn');
        voiceBtn.classList.remove('listening');
        voiceBtn.innerHTML = '<i class="fas fa-microphone"></i>';
    };
}

async function sendMessage() {
    stopSpeech(); // Auto-stop before sending

    let userInput = document.getElementById('userInput');
    let userMessage = userInput.value.trim();
    if (!userMessage) return;

    let chatWindow = document.getElementById('chatWindow');
    chatWindow.innerHTML += `<p><strong>You:</strong> ${userMessage}</p>`;

    const typingId = `typing-${Date.now()}`;
    chatWindow.innerHTML += `<p id="${typingId}"><strong>Bot:</strong> <em>Typing...</em></p>`;
    chatWindow.scrollTop = chatWindow.scrollHeight;
    userInput.value = '';

    try {
        const response = await fetch('/chatbot', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ question: userMessage })
        });

        const data = await response.json();
        const typingElem = document.getElementById(typingId);
        if (typingElem) {
            typingElem.innerHTML = `<strong>Bot:</strong> ${data.response}`;
            speakText(data.response);
        }
        chatWindow.scrollTop = chatWindow.scrollHeight;
    } catch (err) {
        console.error("Error fetching bot response:", err);
    }
}

window.addEventListener('beforeunload', stopSpeech);
document.getElementById('userInput').addEventListener('input', stopSpeech);
document.getElementById('userInput').addEventListener('keydown', function(e) {
    if (e.key === 'Enter') sendMessage();
});
