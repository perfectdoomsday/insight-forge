import { ArrowUpRight, Github, Linkedin, Mail, MessageCircle, FileText } from 'lucide-react'

// Replace these placeholders with your real public contact details before publishing.
const WHATSAPP_NUMBER = '+919958737531'
const EMAIL_ADDRESS = 'harsh.mishra7225@gmail.com'
const RESUME_URL = 'https://example.com/your-resume.pdf'
const LINKEDIN_URL = 'https://www.linkedin.com/in/harsh-kumar-mishra-7938491b4/'
const GITHUB_URL = 'https://github.com/perfectdoomsday'

export default function AuthorMenu() {
  return (
    <div className="author-wrap">
      <button className="author-trigger" aria-haspopup="true">Made by Harsh <span className="author-dot">↗</span></button>
      <div className="author-popover" role="menu" aria-label="Harsh contact links">
        <div className="author-heading"><strong>Harsh Kumar Mishra</strong><span>AI · Data · Engineering</span></div>
        <a role="menuitem" href={`https://wa.me/${WHATSAPP_NUMBER}`} target="_blank" rel="noreferrer"><MessageCircle size={16}/> WhatsApp <ArrowUpRight size={14}/></a>
        <a role="menuitem" href={`mailto:${EMAIL_ADDRESS}`}><Mail size={16}/> Email <ArrowUpRight size={14}/></a>
        <a role="menuitem" href={RESUME_URL} target="_blank" rel="noreferrer"><FileText size={16}/> Résumé <ArrowUpRight size={14}/></a>
        <a role="menuitem" href={LINKEDIN_URL} target="_blank" rel="noreferrer"><Linkedin size={16}/> LinkedIn <ArrowUpRight size={14}/></a>
        <a role="menuitem" href={GITHUB_URL} target="_blank" rel="noreferrer"><Github size={16}/> GitHub <ArrowUpRight size={14}/></a>
        <p>Links are placeholders until configured.</p>
      </div>
    </div>
  )
}
