document.addEventListener('DOMContentLoaded', () => {
    const chatForm = document.getElementById('chat-form');
    const userInput = document.getElementById('user-input');
    const sendBtn = document.getElementById('send-btn');
    const chatContainer = document.getElementById('chat-container');
    const errorMsg = document.getElementById('error-msg');
    const progressFill = document.getElementById('progress-fill');

    let sessionId = null;
    let isComplete = false;
    let audioCtx = null;
    let currentTypingBubble = null;
    let isFirstMessage = true;

    const states = [
        'greeting', 'story_elicit', 'reflection', 'consent_gate',
        'letter_gen', 'action_choice', 'action_exec', 'closure'
    ];

    // Configure marked to use standard line breaks
    marked.use({ breaks: true });

    // ==========================================
    // 1. Ambient Audio Synthesizer
    // ==========================================
    function playChime() {
        if (!audioCtx) {
            try {
                audioCtx = new (window.AudioContext || window.webkitAudioContext)();
            } catch (e) {
                return;
            }
        }
        if (audioCtx.state === 'suspended') audioCtx.resume();

        const osc = audioCtx.createOscillator();
        const gainNode = audioCtx.createGain();
        
        osc.type = 'sine';
        osc.frequency.setValueAtTime(432, audioCtx.currentTime); // Meditative 432Hz
        
        gainNode.gain.setValueAtTime(0, audioCtx.currentTime);
        gainNode.gain.linearRampToValueAtTime(0.08, audioCtx.currentTime + 0.1);
        gainNode.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + 3);
        
        osc.connect(gainNode);
        gainNode.connect(audioCtx.destination);
        
        osc.start();
        osc.stop(audioCtx.currentTime + 3);
    }

    // ==========================================
    // 2. UI Helpers (Markdown, Smooth Scroll)
    // ==========================================
    function appendMessage(role, text) {
        const msgDiv = document.createElement('div');
        msgDiv.className = `message ${role}`;

        const labelDiv = document.createElement('div');
        labelDiv.className = 'message-label';
        labelDiv.innerText = role === 'user' ? 'You' : 'GriefBot';

        const bubbleDiv = document.createElement('div');
        bubbleDiv.className = 'message-bubble';
        
        if (role === 'bot') {
            // Safely parse Markdown for bot messages
            bubbleDiv.innerHTML = DOMPurify.sanitize(marked.parse(text));
            
            // Play chime if it's not the very first automatic greeting
            if (!isFirstMessage) playChime();
            isFirstMessage = false;
        } else {
            // Plain text for user to prevent any weird parsing
            bubbleDiv.innerText = text;
        }

        msgDiv.appendChild(labelDiv);
        msgDiv.appendChild(bubbleDiv);
        chatContainer.appendChild(msgDiv);

        // Smooth auto-scroll
        chatContainer.scrollTo({ top: chatContainer.scrollHeight, behavior: 'smooth' });
    }

    function showTypingIndicator() {
        const msgDiv = document.createElement('div');
        msgDiv.className = 'message bot';
        msgDiv.id = 'typing-msg';

        const labelDiv = document.createElement('div');
        labelDiv.className = 'message-label';
        labelDiv.innerText = 'GriefBot';

        const bubbleDiv = document.createElement('div');
        bubbleDiv.className = 'typing-bubble';
        bubbleDiv.innerHTML = '<div class="dot"></div><div class="dot"></div><div class="dot"></div>';

        msgDiv.appendChild(labelDiv);
        msgDiv.appendChild(bubbleDiv);
        chatContainer.appendChild(msgDiv);
        
        chatContainer.scrollTo({ top: chatContainer.scrollHeight, behavior: 'smooth' });
        currentTypingBubble = msgDiv;
    }

    function removeTypingIndicator() {
        if (currentTypingBubble) {
            currentTypingBubble.remove();
            currentTypingBubble = null;
        }
    }

    // ==========================================
    // 3. Transcript Download Feature
    // ==========================================
    function appendDownloadButton() {
        let transcript = "GriefBot — Ritual of Release Transcript\n\n";
        const messages = document.querySelectorAll('.message');
        
        messages.forEach(msg => {
            if (msg.id === 'typing-msg') return;
            const label = msg.querySelector('.message-label').innerText;
            const bubbleText = msg.querySelector('.message-bubble').innerText; // Extracts raw text from HTML
            transcript += `${label}:\n${bubbleText}\n\n`;
        });
        
        const btn = document.createElement('a');
        btn.className = 'action-btn';
        btn.innerText = 'Save Ritual Transcript';
        btn.href = 'data:text/plain;charset=utf-8,' + encodeURIComponent(transcript);
        btn.download = 'GriefBot_Transcript.txt';
        
        const wrapper = document.createElement('div');
        wrapper.style.textAlign = 'center';
        wrapper.style.marginTop = '16px';
        wrapper.appendChild(btn);
        
        chatContainer.appendChild(wrapper);
        chatContainer.scrollTo({ top: chatContainer.scrollHeight, behavior: 'smooth' });
    }

    function updateProgress(progress, ritualState) {
        progressFill.style.width = `${progress * 100}%`;
        let hitState = false;
        states.forEach(state => {
            const el = document.getElementById(`step-${state}`);
            if (el) {
                if (state === ritualState) {
                    el.classList.add('active');
                    hitState = true;
                } else if (!hitState) {
                    el.classList.add('active');
                } else {
                    el.classList.remove('active');
                }
            }
        });
    }

    function setLoading(isLoading) {
        userInput.disabled = isLoading;
        sendBtn.disabled = isLoading;
        if (isLoading) {
            showTypingIndicator();
            errorMsg.classList.add('hidden');
        } else {
            removeTypingIndicator();
            userInput.focus();
        }
    }

    // ==========================================
    // 4. API Communication
    // ==========================================
    async function sendMessage(text) {
        setLoading(true);
        errorMsg.classList.add('hidden');

        try {
            const payload = {
                message: text,
                session_id: sessionId
            };

            const response = await fetch('/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.detail || 'Network response was not ok');
            }

            const data = await response.json();
            sessionId = data.session_id;
            
            removeTypingIndicator();
            appendMessage('bot', data.reply);
            updateProgress(data.progress, data.ritual_state);
            
            isComplete = data.is_complete;
            if (isComplete) {
                userInput.disabled = true;
                userInput.placeholder = "Ritual complete.";
                sendBtn.disabled = true;
                
                // Add the download transcript button
                setTimeout(appendDownloadButton, 1000);
            }

        } catch (error) {
            console.error('Error:', error);
            removeTypingIndicator();
            errorMsg.innerText = error.message;
            errorMsg.classList.remove('hidden');
        } finally {
            if (!isComplete && !errorMsg.classList.contains('hidden') === false) {
                setLoading(false);
            }
        }
    }

    // Init
    sendMessage("start");

    chatForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const text = userInput.value.trim();
        
        if (!text || isComplete) return;

        appendMessage('user', text);
        userInput.value = '';
        
        sendMessage(text);
    });
});
