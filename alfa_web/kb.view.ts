namespace $.$$ {

	type Doc = { doc_id: string, title: string, date: string, paragraphs: number }

	export class $bog_agentalfa_alfa_web_kb extends $.$bog_agentalfa_alfa_web_kb {

		override doc_id() {
			return this.$.$mol_state_arg.value( 'kbdoc' ) ?? ''
		}

		override para() {
			return this.$.$mol_state_arg.value( 'kbpara' ) ?? ''
		}

		override quote() {
			return this.$.$mol_state_arg.value( 'kbq' ) ?? ''
		}

		@ $mol_mem
		listing() {
			return this.api().json< { source: string, docs: Doc[] } >( '/kb/docs' )
		}

		override source_note() {
			return `Источник базы знаний: ${ this.listing().source } (alfa_kb.source в agent/config.yaml) · документов: ${ this.listing().docs.length }`
		}

		override pages() {
			return [ this.List(), ... this.doc_id() ? [ this.Doc() ] : [] ]
		}

		visible() {
			const query = this.query().toLowerCase()
			return this.listing().docs.filter( doc => `${ doc.title } ${ doc.doc_id }`.toLowerCase().includes( query ) )
		}

		override docs() {
			return this.visible().map( doc => this.Doc_link( doc.doc_id ) )
		}

		override doc_arg( id: string ) {
			return { kbdoc: id, kbpara: null, kbq: null }
		}

		override doc_title( id: string ) {
			return this.listing().docs.find( doc => doc.doc_id === id )?.title ?? id
		}

		override doc_meta( id: string ) {
			const doc = this.listing().docs.find( doc => doc.doc_id === id )
			return doc ? [ doc.doc_id, doc.date, `абзацев: ${ doc.paragraphs }` ].filter( Boolean ).join( ' · ' ) : id
		}

	}

	export class $bog_agentalfa_alfa_web_kb_doc extends $.$bog_agentalfa_alfa_web_kb_doc {

		@ $mol_mem
		data() {
			return this.api().json< { doc_id: string, title: string, date: string, paragraphs: { id: string, text: string }[] } >( `/kb/docs/${ encodeURIComponent( this.id() ) }` )
		}

		override doc_title() {
			return this.data().title
		}

		override meta() {
			const d = this.data()
			return [ d.doc_id, d.date ].filter( Boolean ).join( ' · ' )
		}

		override paragraphs() {
			return this.data().paragraphs.map( p => this.Para( p.id ) )
		}

		override para_id( id: string ) {
			return id
		}

		override para_text( id: string ) {
			return this.data().paragraphs.find( p => p.id === id )?.text ?? ''
		}

		override para_hit( id: string ) {
			return id === this.para()
		}

		override para_quote( id: string ) {
			return id === this.para() ? this.quote() : ''
		}

	}

	export class $bog_agentalfa_alfa_web_kb_para extends $.$bog_agentalfa_alfa_web_kb_para {

		range() {
			const quote = this.quote().trim()
			if( !quote ) return null
			const pattern = quote.split( /\s+/ ).map( word => word.replace( /[.*+?^${}()|[\]\\]/g, '\\$&' ) ).join( '\\s+' )
			const found = new RegExp( pattern, 'i' ).exec( this.text() )
			return found ? { from: found.index, to: found.index + found[ 0 ].length } : null
		}

		override mark_text() {
			const range = this.range()
			return range ? this.text().slice( range.from, range.to ) : ''
		}

		override parts() {
			const range = this.range()
			if( !range ) return [ this.text() ]
			return [ this.text().slice( 0, range.from ), this.Mark(), this.text().slice( range.to ) ]
		}

		override auto() {
			return [
				... super.auto(),
				... this.hit() ? [ new this.$.$mol_after_frame( () => this.dom_node().scrollIntoView( { block: 'center' } ) ) ] : [],
			]
		}

	}

}
