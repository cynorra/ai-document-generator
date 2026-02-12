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
            content = section['content']
            if "### References for this section" in content:
                content = content.split("### References for this section")[0]
            
            # Convert markdown to plain text for DOCX
            content = content.replace('##', '').replace('**', '')
            
            doc.add_heading(section['title'], 1)
            doc.add_paragraph(content.strip())
            doc.add_paragraph()  # Spacing
        
        # Save
        filepath = os.path.join(
            self.export_path,
            filename or f"document_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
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
        """Export to PDF format with academic styling"""
        try:
            filepath = os.path.join(
                self.export_path,
                filename or f"document_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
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
            
            # Define Academic Styles
            # Title
            title_style = ParagraphStyle(
                'AcademicTitle',
                parent=styles['Heading1'],
                fontName='Times-Bold',
                fontSize=24,
                leading=28,
                alignment=1,  # Center
                spaceAfter=30
            )
            
            # Meta info
            meta_style = ParagraphStyle(
                'MetaInfo',
                parent=styles['Normal'],
                fontName='Times-Roman',
                fontSize=12,
                leading=14,
                alignment=1,  # Center
                spaceAfter=6
            )
            
            # Headings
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
            
            # Body text
            body_style = ParagraphStyle(
                'AcademicBody',
                parent=styles['BodyText'],
                fontName='Times-Roman',
                fontSize=12,
                leading=18,  # 1.5 spacing approx
                alignment=4,  # Justify
                spaceAfter=12
            )
            
            # References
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
            
            # Date
            date_str = datetime.now().strftime("%B %d, %Y")
            story.append(Paragraph(f"Date: {date_str}", meta_style))
            
            # Requirements metadata (optional abstract-like info)
            if metadata.get("target_audience"):
                 # Handle possible non-string
                 audience = str(metadata.get("target_audience"))
                 # User requested "Topic:" label instead of "Target Audience:"
                 story.append(Paragraph(f"Topic: {html.escape(audience)}", meta_style))
                 
            story.append(PageBreak())
            
            # --- Content ---
            # Helper to clean markdown roughly for ReportLab
            def format_text(text):
                # Escape XML characters first
                t = html.escape(str(text))
                
                # Safe Bold: **text** -> <b>text</b>
                # Use non-greedy match (.*?) to handle multiple bold sections
                t = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', t)
                
                # Safe Italic: *text* -> <i>text</i>
                t = re.sub(r'\*(.*?)\*', r'<i>\1</i>', t)
                
                return t

            # Consolidate Sources
            # Map URL -> {title, count}
            unique_sources = {}
            
            for section in sections:
                # Section Title
                story.append(Paragraph(html.escape(section.get('title', 'Section')), h1_style))
                
                # Content
                raw_content = section['content']
                
                # Remove reference section from content
                if "### References for this section" in raw_content:
                    raw_content = raw_content.split("### References for this section")[0]
                
                # Collect sources from this section's metadata if present
                if section.get("sources"):
                     for s in section["sources"]:
                         if isinstance(s, str):
                             # Just a url
                             if s not in unique_sources:
                                 unique_sources[s] = {"url": s, "title": s} # Use URL as title
                         elif isinstance(s, dict):
                             url = s.get("url")
                             if url and url not in unique_sources:
                                 unique_sources[url] = {
                                     "url": url, 
                                     "title": s.get("title", url)
                                 }

                # Render paragraphs
                paras = raw_content.split('\n\n')
                for p in paras:
                    p = p.strip()
                    if not p: continue
                    
                    # Check for subheaders
                    if p.startswith('##'):
                        # Determine level
                        level = p.count('#')
                        # ESCAPE HEADER TEXT
                        clean_p = html.escape(p.replace('#', '').strip())
                        style = h2_style if level > 1 else h1_style
                        story.append(Paragraph(clean_p, style))
                    else:
                        # Normal text
                        story.append(Paragraph(format_text(p), body_style))
                
                story.append(PageBreak())
                
            # --- References ---
            if unique_sources:
                story.append(Paragraph("References", h1_style))
                story.append(Spacer(1, 0.2*inch))
                
                # Sort sources
                sorted_sources = sorted(unique_sources.values(), key=lambda x: x['title'])
                
                for i, src in enumerate(sorted_sources, 1):
                    # APA-style-ish: [i] Title. URL.
                    try:
                         # Ensure formatting
                         title_val = src.get('title')
                         url_val = src.get('url')
                         
                         safe_title = html.escape(str(title_val if title_val else 'Unknown Source'))
                         safe_url = html.escape(str(url_val if url_val else ''))
                         
                         ref_text = f"[{i}] {safe_title}. <br/>Available at: {safe_url}"
                         story.append(Paragraph(ref_text, ref_style))
                         story.append(Spacer(1, 0.1*inch))
                    except Exception as e:
                         logger.warning(f"Error formating reference {i}: {e}")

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
