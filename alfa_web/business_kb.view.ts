namespace $.$$ {

	type Doc = { doc_id: string, title: string, date: string, paragraphs: { id: string, text: string }[] }

	export class $bog_agentalfa_alfa_web_business_kb extends $.$bog_agentalfa_alfa_web_business_kb {

		ref() {
			return this.client().kb_ref()
		}

		override opened() {
			return !!this.ref()
		}

		override parts() {
			return this.ref() ? [ this.Box() ] : []
		}

		doc_id() {
			return this.ref().slice( 'alfa:'.length ).split( '#' )[ 0 ]
		}

		para_id() {
			return this.ref().split( '#' )[ 1 ] ?? ''
		}

		@ $mol_mem
		doc() {
			return this.client().json< Doc >( `/kb/docs/${ encodeURIComponent( this.doc_id() ) }` )
		}

		override title() {
			const doc = this.doc()
			return [ doc.title, doc.date ].filter( Boolean ).join( ' · ' )
		}

		// цитата справочного материала — единственное место, где показывается исходный текст
		override excerpt() {
			return this.doc().paragraphs.find( p => p.id === this.para_id() )?.text ?? this.doc().paragraphs[ 0 ]?.text ?? ''
		}

		// полный документ — отдельная страница, только в новом окне
		override full_uri() {
			const here = this.$.$mol_dom_context.location
			return `${ here.origin }${ here.pathname }#!client_kbdoc=${ encodeURIComponent( this.doc_id() ) }/client_kbpara=${ encodeURIComponent( this.para_id() ) }`
		}

		override close() {
			this.client().kb_ref( '' )
		}

	}

}
