"""
Export Service
Exports documents to DOCX and PDF formats
"""
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from typing import List, Dict
from orchestrator.state import DocumentSection
from loguru import logger
from config import settings
import os
import markdown
import html
from datetime import datetime
import re


class ExportService:
    
    def __init__(self):
        self.export_path = settings.export_path
        os.makedirs(self.export_path, exist_ok=True)
    
    def export_to_docx(
        self,
        sections: List[DocumentSection],
        metadata: Dict,
        filename: str = None
    ) -> str:
        """Export to DOCX format"""
        doc = Document()
        
        # Title page
        title = doc.add_heading(metadata.get("topic", "Document"), 0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        # Removed "Generated" line as requested
        doc.add_page_break()
        
        # Table of contents (simple)
        doc.add_heading("Table of Contents", 1)
        for i, section in enumerate(sections, 1):
            doc.add_paragraph(f"{i}. {section['title']}", style='List Number')
        doc.add_page_break()
        
        # Sections
        for section in sections:
            # Clean content: Remove "### References for this section" and everything after
            # Clean content: Remove "### References for this section" and everything after
            content = section['content']
            if "### References for this section" in content:
                content = content.split("### References for this section")[0]
            
            # Add Section Title (Heading 1)
            doc.add_heading(section['title'], 1)
            
            # Parse Markdown Content
            import re
            lines = content.split('\n')
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                
                # Handle Headings
                if line.startswith('#'):
                    # Count level
                    level = min(line.count('#'), 3) + 1 # +1 because section title is H1
                    text = line.replace('#', '').strip()
                    doc.add_heading(text, level)
                
                # Handle List Items (Bullet)
                elif line.startswith('- ') or line.startswith('* '):
                    text = line[2:].strip()
                    p = doc.add_paragraph(text, style='List Bullet')
                
                # Handle List Items (Numbered)
                elif re.match(r'^\d+\.', line):
                    text = re.sub(r'^\d+\.', '', line).strip()
                    p = doc.add_paragraph(text, style='List Number')
                
                # Normal Paragraph
                else:
                    # Simple bold/italic cleanup for Word (Markdown to Plain)
                    # Removing ** and * markers but keeping text
                    clean_text = line.replace('**', '').replace('*', '')
                    doc.add_paragraph(clean_text)

            doc.add_page_break()
        
        # Save
        # Filename handling
        if not filename:
            safe_topic = re.sub(r'[^\w\s-]', '', metadata.get("topic", "Document")).strip().replace(' ', '_')
            filename = f"{safe_topic}.docx"
            
        filepath = os.path.join(
            self.export_path,
            filename
        )
        doc.save(filepath)
        
        logger.success(f"DOCX exported: {filepath}")
        return filepath
    
    def export_to_pdf(
        self,
        sections: List[DocumentSection],
        metadata: Dict,
        filename: str = None
    ) -> str:
        """Export to PDF format with academic styling and consistent citations"""
        try:
            # Filename handling
            if not filename:
                safe_topic = re.sub(r'[^\w\s-]', '', metadata.get("topic", "Document")).strip().replace(' ', '_')
                filename = f"{safe_topic}.pdf"
                
            filepath = os.path.join(
                self.export_path,
                filename
            )
            
            doc = SimpleDocTemplate(
                filepath,
                pagesize=letter,
                rightMargin=72,
                leftMargin=72,
                topMargin=72,
                bottomMargin=72
            )
            
            styles = getSampleStyleSheet()
            
            # --- Define Academic Styles ---
            title_style = ParagraphStyle(
                'AcademicTitle',
                parent=styles['Heading1'],
                fontName='Times-Bold',
                fontSize=24,
                leading=28,
                alignment=1,  # Center
                spaceAfter=30
            )
            
            meta_style = ParagraphStyle(
                'MetaInfo',
                parent=styles['Normal'],
                fontName='Times-Roman',
                fontSize=12,
                leading=14,
                alignment=1,  # Center
                spaceAfter=6
            )
            
            h1_style = ParagraphStyle(
                'AcademicH1',
                parent=styles['Heading1'],
                fontName='Times-Bold',
                fontSize=16,
                leading=20,
                spaceBefore=20,
                spaceAfter=12
            )
            
            h2_style = ParagraphStyle(
                'AcademicH2',
                parent=styles['Heading2'],
                fontName='Times-Bold',
                fontSize=14,
                leading=18,
                spaceBefore=16,
                spaceAfter=10
            )
            
            body_style = ParagraphStyle(
                'AcademicBody',
                parent=styles['BodyText'],
                fontName='Times-Roman',
                fontSize=12,
                leading=18,
                alignment=4,  # Justify
                spaceAfter=12
            )
            
            ref_style = ParagraphStyle(
                'Reference',
                parent=styles['BodyText'],
                fontName='Times-Roman',
                fontSize=10,
                leading=12,
                spaceAfter=6
            )

            story = []
            
            # --- Title Page ---
            story.append(Spacer(1, 2*inch))
            story.append(Paragraph(html.escape(metadata.get("topic", "Document")), title_style))
            story.append(Spacer(1, 0.5*inch))
            
            date_str = datetime.now().strftime("%B %d, %Y")
            story.append(Paragraph(f"Date: {date_str}", meta_style))
            
            if metadata.get("target_audience"):
                 audience = str(metadata.get("target_audience"))
                 story.append(Paragraph(f"Topic: {html.escape(audience)}", meta_style))
                 
            story.append(PageBreak())
            
            # --- Citation Processing ---
            # We need to re-index all citations to be global
            global_sources = [] # List of {url, title, id}
            url_map = {} # url -> global_id (1-based)
            next_id = 1

            # Helper to clean markdown roughly for ReportLab
            def format_text(text):
                # Escape XML first
                t = html.escape(str(text))
                # Restore bold/italic tags
                t = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', t)
                t = re.sub(r'\*(.*?)\*', r'<i>\1</i>', t)
                return t

            # Process Sections
            for section in sections:
                story.append(Paragraph(html.escape(section.get('title', 'Section')), h1_style))
                
                raw_content = section['content']
                local_sources = section.get('sources', [])
                
                # Cleanup local references block if present
                if "### References for this section" in raw_content:
                    raw_content = raw_content.split("### References for this section")[0]

                # Callback to replace local [N] with global [M]
                def replace_citation(match):
                    nonlocal next_id
                    try:
                        local_idx = int(match.group(1)) - 1
                        if 0 <= local_idx < len(local_sources):
                            src = local_sources[local_idx]
                            # Handle string vs dict sources
                            if isinstance(src, str):
                                url = src
                                title = src
                            else:
                                url = src.get('url', '')
                                title = src.get('title', url)
                            
                            if not url: return match.group(0) # Keep original if no URL

                            if url not in url_map:
                                url_map[url] = next_id
                                global_sources.append({"id": next_id, "url": url, "title": title})
                                next_id += 1
                            
                            return f"[{url_map[url]}]"
                    except Exception:
                        pass
                    return match.group(0) # Fallback

                # Apply citation replacement
                # Look for [1], [12], etc.
                processed_content = re.sub(r'\[(\d+)\]', replace_citation, raw_content)

                # Render paragraphs
                paras = processed_content.split('\n\n')
                for p in paras:
                    p = p.strip()
                    if not p: continue
                    
                    if p.startswith('##'):
                        level = p.count('#')
                        clean_p = html.escape(p.replace('#', '').strip())
                        style = h2_style if level > 1 else h1_style
                        story.append(Paragraph(clean_p, style))
                    else:
                        story.append(Paragraph(format_text(p), body_style))
                
                story.append(PageBreak())
                
            # --- References ---
            if global_sources:
                story.append(Paragraph("References", h1_style))
                story.append(Spacer(1, 0.2*inch))
                
                # Sort by ID (appearance order)
                sorted_sources = sorted(global_sources, key=lambda x: x['id'])
                
                for src in sorted_sources:
                    try:
                         safe_title = html.escape(str(src['title']))
                         safe_url = html.escape(str(src['url']))
                         # Format: [1] Title. Available at: URL
                         ref_text = f"[{src['id']}] {safe_title}.<br/><font size=9 color='blue'>Available at: {safe_url}</font>"
                         story.append(Paragraph(ref_text, ref_style))
                         story.append(Spacer(1, 0.1*inch))
                    except Exception as e:
                         logger.warning(f"Error formatting reference {src['id']}: {e}")

            doc.build(story)
            
            logger.success(f"PDF exported: {filepath}")
            return filepath
            
        except Exception as e:
            logger.error(f"PDF Export failed: {e}")
            raise


# Singleton
_export_service = None

def get_export_service() -> ExportService:
    global _export_service
    if _export_service is None:
        _export_service = ExportService()
    return _export_service
