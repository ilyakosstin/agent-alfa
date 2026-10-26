namespace $.$$ {

	type Doc = { doc_id: string, title: string, date: string }
	type Fact = { id: string, statement: string }

	// «На чём основан вывод»: весь набор использованных источников — новости, материалы Альфа-Банка, данные компании, выводы ИИ
	export class $bog_agentalfa_alfa_web_business_basis extends $.$bog_agentalfa_alfa_web_business_basis {

		item() {
			return this.client().item( this.index() )!
		}

		refs() {
			return $bog_agentalfa_alfa_web_business_item_refs( this.item() )
		}

		news_list() {
			const used = new Set( this.refs() )
			return this.client().sources( this.index() ).filter( source => used.has( source.ref ) )
		}

		alfa_refs() {
			const docs = new Set< string >()
			const refs = [ ... this.item().consequences.flatMap( c => [ ... c.refs ?? [], ... ( c.bank_facts ?? [] ).map( f => f.ref ), ... ( c.details ?? [] ).flatMap( d => d.refs ?? [] ) ] ) , ... this.item().basis ]
			return refs.filter( ref => ref.startsWith( 'alfa:' ) && !docs.has( ref.split( '#' )[ 0 ] ) && !!docs.add( ref.split( '#' )[ 0 ] ) )
		}

		company_refs() {
			return this.refs().length ? [ ... new Set( [ ... this.item().what_happened, ... this.item().why_it_matters, ... this.item().consequences, ... this.item().consequences.flatMap( c => c.details ?? [] ) ]
				.flatMap( c => c.refs ?? [] ).filter( ref => ref.startsWith( 'company:' ) ).map( ref => ref.split( '#' )[ 0 ] ) ) ] : []
		}

		@ $mol_mem
		facts() {
			return this.client().json< { facts: Fact[] } >( `/companies/${ encodeURIComponent( this.client().company_id() ) }` ).facts
		}

		ai_count() {
			const item = this.item()
			return [ ... item.consequences, ... item.consequences.flatMap( c => c.details ?? [] ) ].filter( c => c.origin === 'model_inference' ).length
		}

		override parts() {
			const news = this.news_list().length, alfa = this.alfa_refs().length, company = this.company_refs().length
			return [
				this.Summary(),
				... news ? [ this.News_title(), this.News() ] : [],
				... alfa ? [ this.Alfa_title(), this.Alfa() ] : [],
				... company ? [ this.Company_title(), this.Company() ] : [],
				this.Ai_title(), this.Ai(),
			]
		}

		override summary() {
			return `Использовано: новостей — ${ this.news_list().length }, материалов Альфа-Банка — ${ this.alfa_refs().length }, фактов о вашей компании — ${ this.company_refs().length }.`
		}

		override news() {
			return this.news_list().map( source => this.News_row( source.ref ) )
		}

		source( ref: string ) {
			return this.news_list().find( source => source.ref === ref )!
		}

		override news_uri( ref: string ) {
			return this.source( ref ).url ?? ''
		}

		override news_title( ref: string ) {
			return this.source( ref ).title ?? 'Источник'
		}

		override news_meta( ref: string ) {
			const source = this.source( ref )
			return [ source.source, source.published_at?.slice( 0, 10 ) ].filter( Boolean ).join( ' · ' )
		}

		override alfa() {
			return this.alfa_refs().map( ref => this.Alfa_row( ref ) )
		}

		doc( ref: string ) {
			return this.client().json< Doc >( `/kb/docs/${ encodeURIComponent( ref.slice( 'alfa:'.length ).split( '#' )[ 0 ] ) }` )
		}

		override alfa_title( ref: string ) {
			const doc = this.doc( ref )
			return [ doc.title, doc.date ].filter( Boolean ).join( ' · ' )
		}

		override alfa_open( ref: string ) {
			this.client().kb_ref( ref )
		}

		override company() {
			return this.company_refs().map( ref => this.Company_row( ref ) )
		}

		override company_text( ref: string ) {
			const id = ref.split( ':' ).pop()
			return this.facts().find( fact => fact.id === id )?.statement ?? 'Данные профиля компании'
		}

		override ai_text() {
			return `Риски и возможности сформулированы ИИ (${ this.ai_count() } выводов) на основе перечисленных источников; выводы не являются позицией банка.`
		}

	}

}
