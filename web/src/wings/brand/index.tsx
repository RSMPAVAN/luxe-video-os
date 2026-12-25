import { Page } from '../../parts'
import './style.css'

export function BrandRequest({ id }: { id?: string }) {
  return <Page title="Brand request" lead={'Everything the brand wants in its video.'}><p className="muted">{id ?? ''}</p></Page>
}

export function StoryBuilder({ id }: { id?: string }) {
  return <Page title="Story builder" lead={'Style, characters, elements and story for one brand.'}><p className="muted">{id ?? ''}</p></Page>
}
