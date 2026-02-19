import React, { useEffect, useState } from 'react';
import { X, Calendar, FileText, Trash2, PenTool, Check } from 'lucide-react';

export default function SessionList({ onClose, onSelect, activeSessionId }) {
    const [sessions, setSessions] = useState([]);
    const [loading, setLoading] = useState(true);
    const [editingId, setEditingId] = useState(null);
    const [editValue, setEditValue] = useState("");

    useEffect(() => {
        fetchSessions();
    }, []);

    const fetchSessions = async () => {
        try {
            const res = await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/sessions`);
            const data = await res.json();
            setSessions(data.sessions || []);
        } catch (error) {
            console.error('Failed to fetch sessions:', error);
        } finally {
            setLoading(false);
        }
    };

    const startEditing = (e, session) => {
        e.stopPropagation();
        setEditingId(session.session_id);
        setEditValue(session.topic || "");
    };

    const handleSaveTitle = async (sessionId) => {
        if (!editValue.trim()) return;

        try {
            const res = await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/sessions/${sessionId}/rename`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ topic: editValue })
            });

            if (res.ok) {
                setSessions(prev => prev.map(s =>
                    s.session_id === sessionId ? { ...s, topic: editValue } : s
                ));
                setEditingId(null);
            }
        } catch (error) {
            console.error('Failed to rename session:', error);
        }
    };

    const handleDelete = async (e, sessionId) => {
        e.stopPropagation();
        if (!window.confirm('Are you sure you want to delete this session?')) return;

        try {
            await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/sessions/${sessionId}`, {
                method: 'DELETE'
            });
            setSessions(prev => prev.filter(s => s.session_id !== sessionId));
        } catch (error) {
            console.error('Failed to delete session:', error);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4 animate-in fade-in duration-200">
            <div className="w-full max-w-2xl bg-white rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[80vh] animate-in zoom-in-95 duration-200">
                <div className="flex items-center justify-between p-6 border-b border-gray-100 bg-gray-50/50">
                    <div>
                        <h2 className="text-xl font-bold text-gray-900">Chat History</h2>
                        <p className="text-sm text-gray-500">Select a document to resume working</p>
                    </div>
                    <button onClick={onClose} className="p-2 hover:bg-gray-100 rounded-lg text-gray-500 transition-colors">
                        <X className="w-5 h-5" />
                    </button>
                </div>

                <div className="overflow-y-auto p-6 space-y-3 bg-gray-50/30">
                    {loading ? (
                        <div className="text-center py-12 text-gray-400 flex flex-col items-center gap-3">
                            <div className="w-6 h-6 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin"></div>
                            <p>Loading sessions...</p>
                        </div>
                    ) : sessions.length === 0 ? (
                        <div className="text-center py-12 text-gray-400">
                            <p>No history found.</p>
                        </div>
                    ) : (
                        sessions.map(session => (
                            <div
                                key={session.session_id}
                                onClick={() => editingId !== session.session_id && onSelect(session.session_id)}
                                className={`group flex items-center gap-4 p-4 rounded-xl border cursor-pointer transition-all hover:shadow-md ${activeSessionId === session.session_id
                                    ? 'border-indigo-200 bg-indigo-50/50 ring-1 ring-indigo-200'
                                    : 'border-gray-200 bg-white hover:border-indigo-200 hover:bg-white'
                                    }`}
                            >
                                <div className={`p-3 rounded-lg flex-shrink-0 ${activeSessionId === session.session_id ? 'bg-indigo-100 text-indigo-600' : 'bg-gray-100 text-gray-500 group-hover:bg-indigo-50 group-hover:text-indigo-600'
                                    }`}>
                                    <FileText className="w-6 h-6" />
                                </div>

                                <div className="flex-1 min-w-0">
                                    {editingId === session.session_id ? (
                                        <input
                                            type="text"
                                            value={editValue}
                                            onChange={(e) => setEditValue(e.target.value)}
                                            onKeyDown={(e) => {
                                                if (e.key === 'Enter') handleSaveTitle(session.session_id);
                                                if (e.key === 'Escape') setEditingId(null);
                                            }}
                                            onClick={(e) => e.stopPropagation()}
                                            autoFocus
                                            className="w-full px-2 py-1 border border-indigo-300 rounded focus:outline-none focus:ring-2 focus:ring-indigo-200"
                                        />
                                    ) : (
                                        <h3 className="font-semibold text-gray-900 truncate text-base">
                                            {session.topic || 'Untitled Document'}
                                        </h3>
                                    )}
                                    <div className="flex items-center gap-3 mt-1.5 text-xs text-gray-500">
                                        <span className="flex items-center gap-1">
                                            <Calendar className="w-3 h-3" />
                                            {new Date(session.updated_at).toLocaleDateString()} {new Date(session.updated_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                                        </span>
                                        <span className="font-mono bg-gray-100 px-1.5 py-0.5 rounded text-[10px] text-gray-400 line-clamp-1 max-w-[100px]">{session.session_id}</span>
                                    </div>
                                </div>

                                <div className="flex items-center gap-1">
                                    {activeSessionId === session.session_id && (
                                        <span className="mr-2 px-2.5 py-1 bg-green-100 text-green-700 text-xs font-medium rounded-full flex items-center gap-1">
                                            <span className="w-1.5 h-1.5 rounded-full bg-green-500"></span>
                                            Active
                                        </span>
                                    )}

                                    {editingId === session.session_id ? (
                                        <button
                                            onClick={(e) => { e.stopPropagation(); handleSaveTitle(session.session_id); }}
                                            className="p-2 text-green-600 hover:bg-green-50 rounded-lg transition-all"
                                            title="Save"
                                        >
                                            <Check className="w-4 h-4" />
                                        </button>
                                    ) : (
                                        <button
                                            onClick={(e) => startEditing(e, session)}
                                            className="p-2 text-gray-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-lg opacity-0 group-hover:opacity-100 transition-all focus:opacity-100"
                                            title="Rename Session"
                                        >
                                            <PenTool className="w-4 h-4" />
                                        </button>
                                    )}

                                    <button
                                        onClick={(e) => handleDelete(e, session.session_id)}
                                        className="p-2 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-lg opacity-0 group-hover:opacity-100 transition-all focus:opacity-100"
                                        title="Delete Session"
                                    >
                                        <Trash2 className="w-4 h-4" />
                                    </button>
                                </div>
                            </div>
                        ))
                    )}
                </div>
            </div>
        </div>
    );
}
