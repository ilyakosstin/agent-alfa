namespace $ {

	export const $bog_agentalfa_panel_roles: Record< string, string > = {
		owner: 'Владелец',
		ceo: 'Генеральный директор',
		cfo: 'Финансовый директор',
		treasurer: 'Казначей',
		accountant: 'Главный бухгалтер',
		other: 'Другая',
	}

	export const $bog_agentalfa_panel_views: Record< string, string > = {
		facts: 'Факты (рекомендуется)',
		narrative: 'Описание текстом',
		tags: 'Только теги',
		raw: 'Сырые данные',
	}

	export const $bog_agentalfa_panel_origins: Record< string, string > = {
		news_fact: 'новость',
		alfa_view: 'банк',
		company_data: 'компания',
		model_inference: 'AI',
	}

	export const $bog_agentalfa_panel_products: Record< string, string > = {
		LOA: 'Кредиты',
		LEA: 'Лизинг',
		DEP: 'Депозиты',
		GAR: 'Гарантии',
		FACTORING: 'Факторинг',
		RKO: 'РКО',
		ZPP: 'Зарплатный проект',
	}

	export function $bog_agentalfa_panel_date( value?: string | null ) {
		return value ? value.slice( 0, 16 ).replace( 'T', ' ' ) : '—'
	}

	export function $bog_agentalfa_panel_clip( text: string, size: number ) {
		return text.length > size ? text.slice( 0, size ) + '…' : text
	}

	export function $bog_agentalfa_panel_ref_arg( ref: string, news_src = 'mock' ): Record< string, string | null > | null {
		const base = ref.split( '#' )[ 0 ]
		const open = ( tab: string, item: string ) => ( {
			section: 'data', tab, item, src: tab === 'news' && news_src === 'api' ? 'api' : null,
			company: null, run: null, preset: null,
		} )
		if( base.startsWith( 'article:' ) ) return open( 'news', base.slice( 8 ) )
		if( base.startsWith( 'web:' ) ) return open( 'web', base.slice( 4 ) )
		if( base.startsWith( 'alfa:' ) ) return open( 'alfa', base.slice( 5 ) )
		if( base.startsWith( 'company:' ) ) return { section: 'companies', company: base.split( ':' )[ 1 ], tab: null, item: null, run: null }
		return null
	}

	export function $bog_agentalfa_panel_claims_text( claims: $bog_agentalfa_panel_dto_claim[] ) {
		return claims.map( claim => `- ${ claim.text }${ claim.quote ? ` («${ claim.quote }»)` : '' }` ).join( '\n' )
	}

}
