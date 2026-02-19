import { useState, useEffect, useRef } from 'react';
import { useDocumentStore } from '../store/documentStore';

export function useWebSocket() {
  /* New debug logs state */
  const [debugLogs, setDebugLogs] = useState([]);
  const [messages, setMessages] = useState([]);
  const [isConnected, setIsConnected] = useState(false);
  const sessionId = useRef(null);
  const ws = useRef(null);

  // Store actions
  const { setSections, setOutline, setPhase, setProgress, setCurrentDocument, setPendingApproval } = useDocumentStore();

  /* Connection Logic */
  const connect = () => {
    // Generate or retrieve session ID if not set
    if (!sessionId.current) {
      const savedSession = localStorage.getItem('doc_gen_session_id');
      if (savedSession) {
        sessionId.current = savedSession;
        console.log('Restoring session:', sessionId.current);
      } else {
        sessionId.current = `session_${Date.now()}`;
        localStorage.setItem('doc_gen_session_id', sessionId.current);
      }
    }

    // Close existing connection if any
    if (ws.current) {
      ws.current.close();
    }

    // Connect WebSocket
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//127.0.0.1:8000/ws/${sessionId.current}`;
    ws.current = new WebSocket(wsUrl);

    ws.current.onopen = () => {
      console.log('WebSocket connected');
      setIsConnected(true);
      addLog('System', 'Connected to server');

      // Request current state on connection
      ws.current.send(JSON.stringify({ type: 'get_state' }));
    };

    ws.current.onmessage = (event) => {
      const data = JSON.parse(event.data);
      addLog('Inbound', data); // Log incoming raw data
      handleMessage(data);
    };

    ws.current.onclose = () => {
      console.log('WebSocket disconnected');
      setIsConnected(false);
      addLog('System', 'Disconnected from server');
    };

    ws.current.onerror = (error) => {
      console.error('WebSocket error:', error);
      addLog('Error', 'WebSocket connection error');
    };
  };

  useEffect(() => {
    connect();

    return () => {
      ws.current?.close();
    };
  }, []);

  const addLog = (type, data) => {
    setDebugLogs(prev => {
      const newLog = {
        timestamp: new Date().toISOString(),
        type,
        data: typeof data === 'string' ? data : JSON.stringify(data)
      };
      // Keep last 50 logs
      return [...prev.slice(-49), newLog];
    });
  };

  const handleMessage = (data) => {
    if (data.type === 'state_update') {
      const newMessages = data.data.conversation || [];
      const { phase, progress, outline, completed_sections, final_document, pending_approval, user_requirements } = data.data;

      // Update Document Store
      if (typeof pending_approval !== 'undefined') setPendingApproval(pending_approval);
      if (phase) setPhase(phase);
      if (progress) setProgress(progress);
      if (outline) setOutline(outline);
      if (completed_sections) setSections(completed_sections);

      // We use currentDocument to store the metadata/requirements including the topic
      if (user_requirements) setCurrentDocument(user_requirements);

      if (newMessages.length > 0) {
        // Don't overwrite if we are currently streaming thoughts
        setMessages(prev => {
          const lastMsg = prev[prev.length - 1];
          if (lastMsg && lastMsg.isThinking) {
            return prev;
          }
          return newMessages;
        });
      }
    } else if (data.type === 'error') {
      // Show error in chat
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: `❌ **Error:** ${data.message}`,
        timestamp: new Date().toISOString(),
        isError: true
      }]);
    } else if (data.type === 'thought_stream') {
      // Create or update a temporary "thinking" message
      setMessages(prev => {
        const lastMsg = prev[prev.length - 1];
        if (lastMsg && lastMsg.isThinking) {
          return [...prev.slice(0, -1), {
            ...lastMsg,
            content: lastMsg.content + data.content
          }];
        } else {
          return [...prev, {
            role: 'assistant',
            content: data.content,
            timestamp: new Date().toISOString(),
            isThinking: true
          }];
        }
      });
    } else if (data.type === 'thought_stream_end') {
      // Mark thinking as done
      setMessages(prev => {
        const lastMsg = prev[prev.length - 1];
        if (lastMsg && lastMsg.isThinking) {
          return [...prev.slice(0, -1), { ...lastMsg, isThinking: false }];
        }
        return prev;
      });
    }
  };

  const sendMessage = (content) => {
    if (!ws.current || ws.current.readyState !== WebSocket.OPEN) {
      console.error('WebSocket not connected');
      return;
    }

    addLog('Outbound', { type: 'user_message', content });



    const message = {
      type: 'user_message',
      content: content
    };

    ws.current.send(JSON.stringify(message));

    // Add to local messages immediately
    setMessages(prev => [...prev, {
      role: 'user',
      content: content,
      timestamp: new Date().toISOString()
    }]);
  };

  const startDocument = (topic, options = {}) => {
    const message = {
      type: 'start',
      content: {
        topic,
        ...options
      }
    };

    addLog('Outbound', message);
    ws.current.send(JSON.stringify(message));
  };

  /* Reset and start fresh session */
  const resetSession = () => {
    localStorage.removeItem('doc_gen_session_id');
    window.location.reload(); // Simplest way to restart cleanly
  };

  /* New Editing Methods */
  const updateTitle = (newTitle) => {
    if (!ws.current) return;

    // Optimistic update
    const { currentDocument, setCurrentDocument } = useDocumentStore.getState();
    if (currentDocument) {
      setCurrentDocument({ ...currentDocument, topic: newTitle });
    }

    ws.current.send(JSON.stringify({
      type: 'update_title',
      content: { title: newTitle }
    }));
  };

  const updateSection = (sectionId, content, title) => {
    if (!ws.current) return;
    ws.current.send(JSON.stringify({
      type: 'update_section',
      content: { section_id: sectionId, content, title }
    }));
  };

  const deleteSection = (sectionId) => {
    if (!ws.current) return;
    ws.current.send(JSON.stringify({
      type: 'delete_section',
      content: { section_id: sectionId }
    }));
  };

  const reorderSection = (sectionId, direction) => {
    if (!ws.current) return;
    ws.current.send(JSON.stringify({
      type: 'reorder_section',
      content: { section_id: sectionId, direction }
    }));
  };

  const approveSection = (sectionId) => {
    if (!ws.current) return;
    ws.current.send(JSON.stringify({
      type: 'approve_section',
      content: { section_id: sectionId }
    }));
  };

  return {
    messages,
    isConnected,
    sendMessage,
    startDocument,
    debugLogs,
    resetSession, // Export reset function
    sessionId: sessionId.current, // Export current session ID
    updateTitle,
    updateSection,
    deleteSection,
    reorderSection,
    approveSection,
    reconnect: connect
  };
}
