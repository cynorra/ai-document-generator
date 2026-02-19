import React, { useState } from 'react';
import { Download, FileText, LayoutTemplate, PenTool, CheckCircle2, AlertCircle, Quote, Trash2, ArrowUp, ArrowDown } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import { motion, AnimatePresence } from 'framer-motion';

export default function EditorPanel({
  sections,
  document: docData,
  sessionId: propSessionId,
  onUpdateTitle,
  onUpdateSection,
  onDeleteSection,
  onReorderSection,
  pendingApproval,
  onApprove,
  onApproveSection
}) {
  const [activeTab, setActiveTab] = useState('preview');

  // Title editing state
  const [isEditingTitle, setIsEditingTitle] = useState(false);
  const [titleVal, setTitleVal] = useState(docData?.topic || 'Untitled Document');

  // Sync local title state if docData changes (and we aren't editing)
  React.useEffect(() => {
    if (!isEditingTitle) {
      setTitleVal(docData?.topic || 'Untitled Document');
    }
  }, [docData?.topic, isEditingTitle]);

  const handleTitleSave = () => {
    onUpdateTitle(titleVal);
    setIsEditingTitle(false);
  };

  const handleExport = async (format) => {
    try {
      // Simulate export delay for better UX
      const btn = document.getElementById(`export-${format}`);
      if (btn) btn.classList.add('animate-pulse');

      const sessionId = propSessionId || docData?.session_id || localStorage.getItem('doc_gen_session_id');

      if (!sessionId) {
        alert('No active session found to export.');
        return;
      }

      const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000';
      const response = await fetch(`${apiUrl}/export/${sessionId}/${format}`);

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(`Export failed: ${errorText}`);
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `document_${sessionId}.${format}`;
      document.body.appendChild(a); // Append to body to ensure click works
      a.click();
      document.body.removeChild(a); // Clean up
      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Export error:', error);
      alert(`Export failed: ${error.message}`);
    } finally {
      const btn = document.getElementById(`export-${format}`);
      if (btn) btn.classList.remove('animate-pulse');
    }
  };

  const fullDocument = sections.map(s => s.content).join('\n\n---\n\n');
  const wordCount = fullDocument.split(/\s+/).filter(Boolean).length;

  return (
    <div className="flex h-full flex-col bg-gray-50/50">
      {/* Editor Header */}
      <div className="flex flex-col gap-4 border-b border-gray-100 bg-white/80 px-6 py-4 backdrop-blur-sm sticky top-0 z-20 shadow-sm">
        <div className="flex items-center justify-between">
          <div>
            {isEditingTitle ? (
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={titleVal}
                  onChange={(e) => setTitleVal(e.target.value)}
                  onBlur={handleTitleSave}
                  onKeyDown={(e) => e.key === 'Enter' && handleTitleSave()}
                  className="text-xl font-heading font-bold text-gray-900 tracking-tight border-b-2 border-indigo-500 focus:outline-none bg-transparent"
                  autoFocus
                />
                <CheckCircle2 className="w-5 h-5 text-green-500 cursor-pointer" onClick={handleTitleSave} />
              </div>
            ) : (
              <h2
                className="text-xl font-heading font-bold text-gray-900 tracking-tight cursor-pointer hover:text-indigo-600 border-b border-transparent hover:border-dashed hover:border-indigo-300 transition-all"
                onClick={() => {
                  setTitleVal(docData?.topic || 'Untitled Document');
                  setIsEditingTitle(true);
                }}
                title="Click to edit title"
              >
                {docData?.topic || 'Untitled Document'}
              </h2>
            )}

            <div className="mt-1 flex items-center gap-3 text-xs font-medium text-gray-400">
              <span className="flex items-center gap-1">
                <LayoutTemplate className="w-3 h-3" />
                {sections.length} sections
              </span>
              <span className="h-1 w-1 rounded-full bg-gray-300"></span>
              <span className="flex items-center gap-1">
                <PenTool className="w-3 h-3" />
                {wordCount} words
              </span>
              <span className="h-1 w-1 rounded-full bg-gray-300"></span>
              <span className="text-green-600 bg-green-50 px-2 py-0.5 rounded-full border border-green-100">
                Auto-saved
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              id="export-docx"
              onClick={() => handleExport('docx')}
              className="group flex items-center gap-2 rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm font-medium text-gray-700 shadow-sm transition-all hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-700 active:scale-95"
            >
              <Download className="h-4 w-4 text-gray-400 group-hover:text-indigo-500 transition-colors" />
              <span>DOCX</span>
            </button>
            <button
              id="export-pdf"
              onClick={() => handleExport('pdf')}
              className="group flex items-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white shadow-md shadow-indigo-200 transition-all hover:bg-indigo-700 hover:shadow-lg hover:shadow-indigo-300 active:scale-95"
            >
              <Download className="h-4 w-4 text-indigo-100 group-hover:text-white transition-colors" />
              <span>PDF</span>
            </button>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex w-full items-center gap-1 rounded-xl bg-gray-100/50 p-1">
          {['preview', 'edit', 'outline', 'sources'].map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`relative flex-1 rounded-lg px-4 py-2 text-sm font-medium transition-all duration-200 capitalize ${activeTab === tab
                ? 'bg-white text-gray-900 shadow-sm ring-1 ring-black/5'
                : 'text-gray-500 hover:bg-gray-200/50 hover:text-gray-700'
                }`}
            >
              {tab === 'edit' ? <span className="flex items-center justify-center gap-2"><PenTool className="w-3 h-3" /> Edit</span> : tab}
            </button>
          ))}
        </div>
      </div>

      {/* Content Area */}
      <div className="flex-1 overflow-y-auto bg-gray-100/30 p-4 sm:p-8 relative">
        <AnimatePresence mode="wait">
          {sections.length === 0 ? (
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              transition={{ duration: 0.3 }}
              className="flex h-full flex-col items-center justify-center text-center"
            >
              <div className="relative mb-6 h-32 w-32">
                <div className="absolute inset-0 animate-pulse rounded-full bg-indigo-100 opacity-50 blur-xl"></div>
                <div className="relative flex h-full w-full items-center justify-center rounded-3xl bg-white shadow-xl shadow-indigo-100 border border-indigo-50">
                  <FileText className="h-12 w-12 text-indigo-300" />
                </div>
              </div>
              <h3 className="text-xl font-heading font-bold text-gray-900">
                Your canvas is empty
              </h3>
              <p className="mt-2 max-w-sm text-sm text-gray-500">
                Start a conversation with the AI to generate your professional document.
              </p>
            </motion.div>
          ) : (
            <motion.div
              key={activeTab}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              transition={{ duration: 0.2 }}
              className="mx-auto max-w-[850px]"
            >
              {activeTab === 'preview' && (
                <div className="min-h-[800px] rounded-xl bg-white px-12 py-16 shadow-xl shadow-gray-200/40 ring-1 ring-gray-900/5 relative overflow-hidden">
                  {/* Page texture/decoration */}
                  <div className="absolute top-0 inset-x-0 h-2 bg-gradient-to-b from-gray-50 to-transparent opacity-50"></div>

                  <article className="prose prose-slate prose-lg max-w-none prose-headings:font-heading prose-headings:font-bold prose-h1:text-4xl prose-h1:tracking-tight prose-a:text-indigo-600 prose-img:rounded-xl prose-strong:text-gray-900 prose-blockquote:border-l-indigo-500 prose-blockquote:bg-indigo-50/30 prose-blockquote:py-1 prose-blockquote:px-4 prose-blockquote:rounded-r-lg">
                    <ReactMarkdown>{fullDocument}</ReactMarkdown>
                  </article>
                </div>
              )}

              {activeTab === 'edit' && (
                <div className="grid gap-6">
                  {sections.map((section, idx) => (
                    <motion.div
                      layout
                      key={section.section_id || idx}
                      initial={{ opacity: 0, y: 20 }}
                      animate={{ opacity: 1, y: 0 }}
                      className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm ring-1 ring-gray-900/5"
                    >
                      <div className="flex justify-between items-start mb-4">
                        <input
                          className="text-lg font-bold text-gray-900 border-b border-transparent focus:border-indigo-500 focus:outline-none w-full mr-4 p-1 bg-transparent"
                          defaultValue={section.title}
                          onBlur={(e) => {
                            if (e.target.value !== section.title) {
                              onUpdateSection(section.section_id, null, e.target.value);
                            }
                          }}
                        />
                        <div className="flex items-center gap-1">
                          <button
                            onClick={() => onReorderSection(section.section_id, 'up')}
                            disabled={idx === 0}
                            className={`p-1 rounded hover:bg-gray-100 ${idx === 0 ? 'text-gray-300 cursor-not-allowed' : 'text-gray-500'}`}
                            title="Move Up"
                          >
                            <ArrowUp className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => onReorderSection(section.section_id, 'down')}
                            disabled={idx === sections.length - 1}
                            className={`p-1 rounded hover:bg-gray-100 ${idx === sections.length - 1 ? 'text-gray-300 cursor-not-allowed' : 'text-gray-500'}`}
                            title="Move Down"
                          >
                            <ArrowDown className="w-4 h-4" />
                          </button>
                          <div className="w-px h-4 bg-gray-200 mx-1"></div>
                          <button
                            onClick={() => {
                              if (window.confirm('Delete this section?')) {
                                onDeleteSection(section.section_id);
                              }
                            }}
                            className="text-red-400 hover:text-red-600 p-1 rounded hover:bg-red-50"
                            title="Delete Section"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </div>

                      <textarea
                        className="w-full min-h-[300px] p-4 rounded-lg bg-gray-50 border border-gray-200 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 font-mono text-sm leading-relaxed resize-y"
                        defaultValue={section.content}
                        onBlur={(e) => {
                          if (e.target.value !== section.content) {
                            onUpdateSection(section.section_id, e.target.value, null);
                          }
                        }}
                      />
                      <div className="mt-2 text-xs text-indigo-500 flex justify-end">
                        * Changes saved automatically on blur
                      </div>
                    </motion.div>
                  ))}
                </div>
              )}

              {activeTab === 'outline' && (
                <div className="grid gap-4">
                  {sections.map((section, idx) => (
                    <motion.div
                      layout
                      key={idx}
                      initial={{ opacity: 0, x: -20 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: idx * 0.05 }}
                      className="group relative overflow-hidden rounded-xl border border-gray-200 bg-white p-5 shadow-sm transition-all hover:border-indigo-200 hover:shadow-md hover:shadow-indigo-50/50"
                    >
                      <div className="flex items-start justify-between">
                        <div className="flex items-start gap-4">
                          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-sm font-bold text-indigo-600 font-mono">
                            {idx + 1}
                          </span>
                          <div>
                            <h3 className="font-heading font-semibold text-gray-900 group-hover:text-indigo-700 transition-colors">
                              {section.title}
                            </h3>
                            <p className="mt-1 text-sm text-gray-500 line-clamp-2">
                              {section.content.substring(0, 120)}...
                            </p>
                          </div>
                        </div>

                        <div className="flex items-center gap-2">
                          <div className="flex flex-col gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                            <button
                              onClick={() => onReorderSection(section.section_id, 'up')}
                              disabled={idx === 0}
                              className={`p-0.5 rounded ${idx === 0 ? 'text-gray-300' : 'text-gray-400 hover:text-indigo-600 hover:bg-indigo-50'}`}
                            >
                              <ArrowUp className="w-3 h-3" />
                            </button>
                            <button
                              onClick={() => onReorderSection(section.section_id, 'down')}
                              disabled={idx === sections.length - 1}
                              className={`p-0.5 rounded ${idx === sections.length - 1 ? 'text-gray-300' : 'text-gray-400 hover:text-indigo-600 hover:bg-indigo-50'}`}
                            >
                              <ArrowDown className="w-3 h-3" />
                            </button>
                            <button
                              onClick={() => {
                                if (window.confirm('Delete this section from outline?')) {
                                  onDeleteSection(section.section_id);
                                }
                              }}
                              className="p-0.5 rounded text-gray-400 hover:text-red-600 hover:bg-red-50"
                              title="Delete Section"
                            >
                              <Trash2 className="w-3 h-3" />
                            </button>
                          </div>

                          {/* Approve Button / Status Badge */}
                          {pendingApproval === `section_${section.section_id}` ? (
                            <button
                              onClick={onApprove}
                              className="flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold bg-indigo-600 text-white hover:bg-indigo-700 shadow-md shadow-indigo-200 transition-all animate-pulse"
                            >
                              <CheckCircle2 className="w-3.5 h-3.5" />
                              Approve
                            </button>
                          ) : (
                            <div
                              onClick={() => !section.approved && onApproveSection(section.section_id)}
                              className={`flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium border transition-colors ${section.approved
                                ? 'bg-green-50 text-green-700 border-green-100'
                                : 'bg-amber-50 text-amber-700 border-amber-100 cursor-pointer hover:bg-amber-100 active:scale-95'
                                }`}
                              title={!section.approved ? "Click to approve" : "Approved"}
                            >
                              {section.approved ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertCircle className="w-3.5 h-3.5" />}
                              {section.approved ? 'Approved' : 'Review'}
                            </div>
                          )}
                        </div>
                      </div>
                    </motion.div>
                  ))}
                </div>
              )}

              {activeTab === 'sources' && (
                <div className="space-y-8 animate-in fade-in duration-300 pb-12">
                  {sections.some(s => s.sources?.length > 0) ? (
                    sections.map((section, secIdx) => {
                      if (!section.sources || section.sources.length === 0) return null;
                      return (
                        <div key={section.section_id || secIdx}>
                          <div className="flex items-center gap-2 mb-3 sticky top-0 bg-gray-50/95 py-2 z-10 backdrop-blur-sm">
                            <span className="flex h-6 w-6 items-center justify-center rounded-md bg-white border border-gray-200 text-xs font-bold text-gray-500 shadow-sm">
                              {secIdx + 1}
                            </span>
                            <h3 className="font-heading font-bold text-gray-700">{section.title}</h3>
                          </div>
                          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                            {section.sources.map((source, i) => {
                              const isString = typeof source === 'string';
                              const url = isString ? source : (source.url || '#');
                              const title = isString ? 'Source Link' : (source.title || 'Untitled Source');
                              const number = !isString && source.number ? source.number : (i + 1);

                              return (
                                <div key={i} className="group relative flex flex-col justify-between rounded-xl border border-gray-200 bg-white p-3 shadow-sm transition-all hover:border-indigo-300 hover:shadow-md">
                                  <div className="flex items-start gap-3">
                                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-indigo-50 text-xs font-bold text-indigo-600 ring-1 ring-indigo-100 group-hover:bg-indigo-600 group-hover:text-white transition-colors">
                                      {number}
                                    </span>
                                    <div className="space-y-1 min-w-0">
                                      <h4 className="line-clamp-2 text-sm font-semibold text-gray-900 leading-tight" title={title}>
                                        {title}
                                      </h4>
                                    </div>
                                  </div>
                                  <a
                                    href={url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="mt-3 block truncate text-xs font-medium text-gray-400 transition-colors hover:text-indigo-600 hover:underline pl-9"
                                  >
                                    {url}
                                  </a>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      );
                    })
                  ) : (
                    <div className="flex flex-col items-center justify-center py-20 text-center opacity-60">
                      <Quote className="mb-4 h-12 w-12 text-gray-300" />
                      <p className="text-lg font-medium text-gray-900">No sources found</p>
                      <p className="text-sm text-gray-500">Citations will appear here as they are generated.</p>
                    </div>
                  )}
                </div>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
