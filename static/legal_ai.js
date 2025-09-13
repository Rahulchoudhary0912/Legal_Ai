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
        document.getElementById('question').value = text;
        askQuestion();
    };

    recognition.onend = function() {
        isListening = false;
        const voiceBtn = document.getElementById('voiceBtn');
        voiceBtn.classList.remove('listening');
        voiceBtn.innerHTML = '<i class="fas fa-microphone"></i>';
    };
}

document.getElementById('uploadForm').addEventListener('submit', async function(event) {
    event.preventDefault();
    stopSpeech(); // Stop speaking before new upload

    let formData = new FormData(this);
    let response = await fetch('/upload_images', { method: 'POST', body: formData });
    let data = await response.json();
    document.getElementById('context').value = data.context;
    document.getElementById('responseSection').style.display = 'block';
});

async function askQuestion() {
    stopSpeech(); // Stop before answering
    let question = document.getElementById('question').value;
    let answerDiv = document.getElementById('answer');
    answerDiv.innerHTML = '<em>Typing...</em>';

    let response = await fetch('/ask_question', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: question })
    });

    let data = await response.json();
    answerDiv.innerText = data.response;
    speakText(data.response);
}

// ✅ Stop speech when page reloads or navigates away
window.addEventListener('beforeunload', stopSpeech);
// Press Enter to submit question
document.getElementById('question').addEventListener('keydown', function(e) {
    if (e.key === 'Enter') {
        e.preventDefault(); // prevent page reload
        askQuestion();
    }
});
