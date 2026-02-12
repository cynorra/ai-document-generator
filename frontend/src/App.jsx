import React, { useState } from 'react';
import ChatPanel from './components/ChatPanel/ChatPanel';
import EditorPanel from './components/EditorPanel/EditorPanel';
import SessionList from './components/SessionList/SessionList';
import { useWebSocket } from './hooks/useWebSocket';
import { useDocumentStore } from './store/documentStore';
import { Sparkles, Activity, FileText, FolderOpen } from 'lucide-react';

function App() {
  const { messages, sendMessage, isConnected, debugLogs, resetSession, sessionId, updateTitle, updateSection, deleteSection, reorderSection } = useWebSocket();
  const { currentDocument, sections } = useDocumentStore();
  const [showHistory, setShowHistory] = useState(false);

  const handleLoadSession = (sid) => {
    localStorage.setItem('doc_gen_session_id', sid);
    window.location.reload();
  };

  return (
    <div className="h-screen flex flex-col bg-gray-50 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-indigo-100/40 via-gray-50 to-gray-50 overflow-hidden font-sans text-gray-800">
      {/* Header */}
      <header className="z-20 border-b border-gray-200/50 bg-white/70 px-6 py-4 backdrop-blur-xl shadow-sm">
        <div className="mx-auto flex max-w-[1920px] items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-lg shadow-indigo-600/20">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-gray-900 font-heading">
                AI Document Generator
              </h1>
              <p className="text-xs font-medium text-gray-500">
                Enterprise Edition v2.1 (Conversational)
              </p>
            </div>
          </div>

          <div className="flex items-center gap-4">
            <div className={`flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors
              ${isConnected
                ? 'border-green-200 bg-green-50 text-green-700'
                : 'border-amber-200 bg-amber-50 text-amber-700'
              }`}>
              <div className={`h-2 w-2 rounded-full ${isConnected ? 'bg-green-500 animate-pulse' : 'bg-amber-500'}`} />
              {isConnected ? 'System Online' : 'Connecting...'}
            </div>

            <button
              onClick={() => setShowHistory(true)}
              className="flex items-center gap-2 rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium text-gray-700 shadow-sm transition-all hover:bg-gray-50 hover:text-gray-900 focus:ring-2 focus:ring-gray-500/20 active:scale-95"
            >
              <FolderOpen className="h-4 w-4" />
              <span>My Documents</span>
            </button>

            <button
              onClick={() => {
                if (window.confirm('Start a new session? Current progress will be saved in history.')) {
                  resetSession();
                }
              }}
              className="flex items-center gap-2 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-sm font-medium text-indigo-700 shadow-sm transition-all hover:bg-indigo-100 hover:text-indigo-900 focus:ring-2 focus:ring-indigo-500/20 active:scale-95"
            >
              <FileText className="h-4 w-4" />
              <span>New Chat</span>
            </button>
            <div className="h-8 w-px bg-gray-200 mx-2 hidden sm:block"></div>
          </div>
        </div>
      </header>

      {/* Main Content - 2 Panel Layout */}
      <div className="flex flex-1 overflow-hidden p-4 sm:p-6 gap-6 max-w-[1920px] mx-auto w-full">
        {/* Left Panel - Chat */}
        <div className="w-full max-w-md flex-shrink-0 animate-slide-up" style={{ animationDelay: '0.1s' }}>
          <div className="h-full overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-xl shadow-gray-200/50 flex flex-col">
            <ChatPanel messages={messages} onSendMessage={sendMessage} />
          </div>
        </div>

        {/* Right Panel - Editor */}
        <div className="flex-1 min-w-0 animate-slide-up flex flex-col gap-4" style={{ animationDelay: '0.2s' }}>
          <div className="flex-1 overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-xl shadow-gray-200/50 flex flex-col relative">
            {/* Texture background for editor */}
            <div className="absolute inset-0 opacity-50 pointer-events-none bg-[url('https://grainy-gradients.vercel.app/noise.svg')] bg-repeat opacity-[0.03]"></div>
            <EditorPanel
              sections={sections}
              document={currentDocument}
              sessionId={sessionId}
              onUpdateTitle={updateTitle}
              onUpdateSection={updateSection}
              onDeleteSection={deleteSection}
              onReorderSection={reorderSection}
            />
          </div>

          {/* Debug Logs Panel (Small, collapsible) */}
          <div className="h-32 bg-gray-900 rounded-xl overflow-hidden shadow-lg flex flex-col shrink-0">
            <div className="bg-gray-800 px-4 py-1 text-xs font-mono text-gray-400 flex justify-between items-center border-b border-gray-700">
              <span>System Logs</span>
              <div className="flex gap-2">
                <span className={isConnected ? "text-green-500" : "text-red-500"}>●</span>
              </div>
            </div>
            <div className="flex-1 overflow-y-auto p-2 font-mono text-[10px] text-green-400">
              {debugLogs.slice(-10).map((log, i) => (
                <div key={i} className="mb-1 border-b border-gray-800 pb-1 font-mono text-[10px]">
                  <span className="text-gray-500">[{new Date(log.timestamp).toLocaleTimeString()}]</span>
                  <span className={`ml-2 font-bold ${log.type === 'Inbound' ? 'text-green-400' :
                    log.type === 'Outbound' ? 'text-blue-400' :
                      log.type === 'Error' ? 'text-red-500' : 'text-gray-400'
                    }`}>{log.type}</span>
                  <span className="text-gray-300 ml-2 block truncate opacity-80" title={log.data}>
                    {log.data}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {showHistory && (
        <SessionList
          activeSessionId={sessionId}
          onClose={() => setShowHistory(false)}
          onSelect={handleLoadSession}
        />
      )}
    </div>
  );
}

export default App;
