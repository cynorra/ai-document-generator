import React, { useState, useRef, useEffect } from 'react';
import { Send, Loader2, Bot, User, Menu } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import { motion, AnimatePresence } from 'framer-motion';

export default function ChatPanel({ messages, onSendMessage }) {
  const [input, setInput] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const messagesEndRef = useRef(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleSend = () => {
    if (!input.trim()) return;

    onSendMessage(input);
    setInput('');
    setIsTyping(true);

    // Simulate typing delay (remove in production if real websocket handles this)
    setTimeout(() => setIsTyping(false), 2000); // Demo only
  };

  const handleKeyPress = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="flex h-full flex-col bg-gray-50/50 relative z-10 w-full">
      {/* Background decoration */}
      <div className="absolute top-0 right-0 -z-10 h-64 w-64 rounded-full bg-indigo-100/50 blur-3xl filter transform translate-x-1/2 -translate-y-1/2"></div>

      {/* Chat Header */}
      <div className="flex items-center justify-between border-b border-gray-100 px-6 py-4 bg-white/80 backdrop-blur-sm sticky top-0 z-20">
        <div>
          <h2 className="text-lg font-heading font-semibold text-gray-900 flex items-center gap-2">
            <Bot className="w-5 h-5 text-indigo-600" />
            AI Assistant
          </h2>
          <p className="text-xs text-green-600 font-medium ml-7 flex items-center gap-1.5">
            <span className="relative flex h-2 w-2">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-green-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2 w-2 bg-green-500"></span>
            </span>
            Online
          </p>
        </div>
        <button className="p-2 hover:bg-gray-100 rounded-full transition-colors text-gray-400 hover:text-gray-600">
          <Menu className="w-5 h-5" />
        </button>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-6 scroll-smooth custom-scrollbar">
        <AnimatePresence initial={false}>
          {messages.length === 0 && (
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              className="flex flex-col items-center justify-center h-full text-center px-6"
            >
              <div className="bg-white p-4 rounded-2xl shadow-lg shadow-indigo-100 mb-6 relative group">
                <div className="absolute inset-0 bg-indigo-500/10 rounded-2xl blur-xl group-hover:bg-indigo-500/20 transition-all duration-500"></div>
                <Bot className="w-12 h-12 text-indigo-600 relative z-10" />
              </div>
              <h3 className="text-xl font-heading font-bold text-gray-900 mb-2">
                Ready to create?
              </h3>
              <p className="text-gray-500 max-w-xs leading-relaxed text-sm">
                I can help plan, research, and write professional documents. What shall we start?
              </p>

              <div className="mt-8 grid w-full gap-2">
                {[
                  "Write a 10-page report on Quantum Computing",
                  "Create a marketing plan for a SaaS startup",
                  "Draft a technical whitepaper about AI Agents"
                ].map((suggestion, i) => (
                  <button
                    key={i}
                    onClick={() => { setInput(suggestion); }}
                    className="w-full rounded-xl border border-gray-200 bg-white px-4 py-3 text-sm text-gray-600 shadow-sm transition-all hover:border-indigo-200 hover:bg-indigo-50/50 hover:text-indigo-700 hover:shadow-md text-left"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </motion.div>
          )}

          {messages.map((msg, idx) => (
            <motion.div
              key={idx}
              initial={{ opacity: 0, y: 10, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ duration: 0.3 }}
              className={`mb-6 flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div className={`flex max-w-[85%] items-end gap-2 ${msg.role === 'user' ? 'flex-row-reverse' : 'flex-row'}`}>

                {/* Avatar */}
                <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border shadow-sm ${msg.role === 'user'
                  ? 'bg-white border-indigo-100 text-indigo-600'
                  : 'bg-indigo-600 border-indigo-600 text-white'
                  }`}>
                  {msg.role === 'user' ? <User className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
                </div>

                {/* Bubble */}
                <div
                  className={`relative rounded-2xl px-5 py-3.5 shadow-sm text-sm leading-relaxed ${msg.role === 'user'
                    ? 'bg-gradient-to-br from-indigo-600 to-indigo-700 text-white rounded-br-none'
                    : 'bg-white border border-gray-100 text-gray-800 rounded-bl-none shadow-md shadow-gray-100/50'
                    }`}
                >
                  {msg.role === 'assistant' ? (
                    <div className="prose prose-sm prose-indigo max-w-none prose-p:my-1 prose-headings:text-indigo-900 prose-headings:font-heading prose-a:text-indigo-600">
                      <ReactMarkdown>{msg.content}</ReactMarkdown>
                    </div>
                  ) : (
                    <p className="whitespace-pre-wrap font-medium">{msg.content}</p>
                  )}

                  <div className={`absolute -bottom-5 text-[10px] font-medium opacity-60 flex items-center gap-1 ${msg.role === 'user' ? 'right-0 text-gray-400' : 'left-0 text-gray-400'
                    }`}>
                    {new Date(msg.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </div>
                </div>
              </div>
            </motion.div>
          ))}

          {isTyping && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              className="flex items-center gap-3 ml-1"
            >
              <div className="h-8 w-8 rounded-full bg-indigo-600 flex items-center justify-center">
                <Bot className="w-4 h-4 text-white" />
              </div>
              <div className="bg-white border border-gray-100 px-4 py-3 rounded-2xl rounded-bl-none shadow-sm flex items-center gap-1">
                <span className="w-1.5 h-1.5 bg-indigo-400 rounded-full animate-bounce [animation-delay:-0.3s]"></span>
                <span className="w-1.5 h-1.5 bg-indigo-400 rounded-full animate-bounce [animation-delay:-0.15s]"></span>
                <span className="w-1.5 h-1.5 bg-indigo-400 rounded-full animate-bounce"></span>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        <div ref={messagesEndRef} className="h-4" />
      </div>

      {/* Input Area */}
      <div className="border-t border-gray-100 bg-white p-4 pb-6 relative z-20">
        <div className="relative flex items-end gap-2 rounded-2xl border border-gray-200 bg-gray-50 p-2 shadow-inner focus-within:border-indigo-300 focus-within:bg-white focus-within:ring-4 focus-within:ring-indigo-100 transition-all duration-300">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyPress={handleKeyPress}
            placeholder="Type instructions for the AI..."
            className="max-h-32 min-h-[50px] w-full resize-none bg-transparent px-3 py-3 text-sm text-gray-900 placeholder-gray-400 focus:outline-none"
            rows={1}
          />
          <button
            onClick={handleSend}
            disabled={!input.trim()}
            className="mb-1 mr-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-lg shadow-indigo-200 transition-all hover:bg-indigo-700 hover:scale-105 active:scale-95 disabled:bg-gray-200 disabled:text-gray-400 disabled:shadow-none disabled:cursor-not-allowed"
          >
            <Send className="w-4 h-4 ml-0.5" />
          </button>
        </div>
        <p className="mt-2 text-center text-[10px] text-gray-400 font-medium">
          Press Shift + Enter for new line • AI can make mistakes, verify important info.
        </p>
      </div>
    </div>
  );
}
