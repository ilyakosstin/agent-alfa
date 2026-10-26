namespace $ {

	export const $bog_agentalfa_alfa_web_roles: Record< string, string > = {
		owner: 'Собственник бизнеса',
		ceo: 'Генеральный директор',
		cfo: 'Финансовый директор',
		accountant: 'Главный бухгалтер',
		treasurer: 'Руководитель казначейства',
		clevel: 'Другой C-level',
		other: 'Другая роль',
	}

	export const $bog_agentalfa_alfa_web_views: Record< string, string > = {
		facts: 'Факты (рекомендуется)',
		narrative: 'Описание текстом',
		tags: 'Только теги',
		raw: 'Сырые данные',
	}

	export const $bog_agentalfa_alfa_web_pipeline_stages: Record< string, string > = {
		cycle: 'цикл',
		sync: 'профили и сюжеты',
		triage: 'оценка',
		notify: 'уведомления',
		quick: 'быстрый анализ',
		deep: 'глубокий анализ',
		settings: 'настройки',
		start: 'старт',
	}

	export const $bog_agentalfa_alfa_web_item_states: Record< string, string > = {
		triaged: 'ждёт быстрого анализа',
		quick: 'быстрый анализ готов',
		quick_skipped: 'агент счёл несущественным',
		quick_failed: 'быстрый анализ не удался',
		deep_running: 'глубокий анализ идёт…',
		deep: 'глубокий анализ готов',
		deep_failed: 'глубокий анализ не удался',
	}

	export const $bog_agentalfa_alfa_web_directions: Record< string, string > = {
		threat: 'угроза',
		opportunity: 'возможность',
		mixed: 'смешанно',
		neutral: 'нейтрально',
	}

	export const $bog_agentalfa_alfa_web_origins: Record< string, string > = {
		news_fact: 'новость',
		alfa_view: 'банк',
		company_data: 'компания',
		model_inference: 'AI',
	}

	export const $bog_agentalfa_alfa_web_products: Record< string, string > = {
		LOA: 'Кредиты',
		LEA: 'Лизинг',
		DEP: 'Депозиты',
		GAR: 'Гарантии',
		FACTORING: 'Факторинг',
		RKO: 'РКО',
		ZPP: 'Зарплатный проект',
	}

	export function $bog_agentalfa_alfa_web_date( value?: string | null ) {
		return value ? value.slice( 0, 16 ).replace( 'T', ' ' ) : '—'
	}

	export function $bog_agentalfa_alfa_web_clip( text: string, size: number ) {
		return text.length > size ? text.slice( 0, size ) + '…' : text
	}

	export function $bog_agentalfa_alfa_web_ref_arg( ref: string, news_src = 'api' ): Record< string, string | null > | null {
		const base = ref.split( '#' )[ 0 ]
		const open = ( tab: string, item: string ) => ( {
			section: 'data', tab, item, src: tab === 'news' && news_src === 'mock' ? 'mock' : null,
			company: null, run: null, preset: null,
		} )
		if( base.startsWith( 'article:' ) ) return open( 'news', base.slice( 8 ) )
		if( base.startsWith( 'web:' ) ) return open( 'web', base.slice( 4 ) )
		if( base.startsWith( 'alfa:' ) ) return $bog_agentalfa_alfa_web_kb_arg( ref )
		if( base.startsWith( 'company:' ) ) return { section: 'companies', company: base.split( ':' )[ 1 ], tab: null, item: null, run: null }
		return null
	}

	export function $bog_agentalfa_alfa_web_kb_arg( ref: string, quote?: string ): Record< string, string | null > {
		const [ doc, para = '' ] = ref.replace( /^alfa:/, '' ).split( '#' )
		return { section: 'kb', kbdoc: doc, kbpara: para || null, kbq: quote || null, company: null, run: null, preset: null, item: null, tab: null, src: null }
	}

	export function $bog_agentalfa_alfa_web_claims_text( claims: $bog_agentalfa_alfa_web_dto_claim[] ) {
		return claims.map( claim => `- ${ claim.text }${ claim.quote ? ` («${ claim.quote }»)` : '' }` ).join( '\n' )
	}

}
