namespace $.$$ {

	export class $bog_agentalfa_alfa_web_article extends $.$bog_agentalfa_alfa_web_article {

		@ $mol_mem
		data() {
			return this.api().json< any >( this.path() )
		}

		override heading() {
			return this.data().title ?? ''
		}

		override body() {
			const data = this.data()
			if( data.poison_pill ) return [ this.Tags(), this.Poison() ]
			return [
				this.Meta(),
				... data.header ? [ this.Tags(), this.Summary() ] : [],
				this.Text(),
				... data.facts?.length ? [ this.Facts() ] : [],
			]
		}

		override meta_text() {
			const d = this.data()
			return [ d.source, $bog_agentalfa_alfa_web_date( d.published_at ), `доверие ${ d.trust }`, ... d.event_id ? [ `событие ${ d.event_id }` ] : [] ].join( ' · ' )
		}

		override url() {
			return this.data().url ?? ''
		}

		@ $mol_mem
		override tags() {
			const d = this.data()
			if( d.poison_pill ) return [ this.Tag( [ d.poison_pill, 'warn' ] ) ]
			const h = d.header
			return [
				... [ h.event_type, h.direction, h.horizon, `релевантность ${ h.business_relevance }` ].map( text => this.Tag( [ text, '' ] ) ),
				... [ ... h.okved_sections, ... h.products_affected, ... h.macro_factors ].map( ( text: string ) => this.Tag( [ text, 'bank' ] ) ),
			]
		}

		override tag_text( key: [ string, string ] ) {
			return key[ 0 ]
		}

		override tag_tone( key: [ string, string ] ) {
			return key[ 1 ]
		}

		override summary() {
			return this.data().header?.summary ?? ''
		}

		override text() {
			return ( this.data().paragraphs ?? [] ).join( '\n\n' )
		}

		override facts() {
			return [ '## Факты', '', ... this.data().facts.map( ( f: any ) => `- **${ f.kind }** ${ f.text }` ) ].join( '\n' )
		}

		override poison() {
			return JSON.stringify( this.data(), null, '\t' )
		}

	}

}
