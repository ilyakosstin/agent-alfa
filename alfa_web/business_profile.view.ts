namespace $.$$ {

	type Block = $bog_agentalfa_alfa_web_doc_block
	type Inline = $bog_agentalfa_alfa_web_doc_inline

	type Company = {
		name: string
		narrative: string
		facts: { id: string, statement: string }[]
		tags: { products?: string[], trade_countries?: string[], regions?: string[], size?: string, ownership?: string, okved_sections?: string[], drivers?: string[] }
		counterparties: Record< string, any >
		raw: { row: Record< string, unknown >, dictionary?: Record< string, string >, derived?: Record< string, any > }
	}

	type Stats = {
		stories: number, analyzed: number, deep: number, notifications: number, updated: string | null
		tiers: Record< string, number >, directions: Record< string, number >
		top: { story_id: string, title: string, icon: string, direction: string | null }[]
	}

	const sections: Record< string, string > = {
		A: 'Сельское хозяйство', B: 'Добыча полезных ископаемых', C: 'Обрабатывающие производства', D: 'Энергетика', E: 'Водоснабжение и отходы',
		F: 'Строительство', G: 'Торговля', H: 'Транспорт и склады', I: 'Гостиницы и общепит', J: 'Информация и связь', K: 'Финансы и страхование',
		L: 'Недвижимость', M: 'Профессиональные услуги', N: 'Административные услуги', O: 'Госуправление', P: 'Образование', Q: 'Здравоохранение',
		R: 'Культура и спорт', S: 'Прочие услуги',
	}

	const products: Record< string, string > = {
		LOA: 'Кредит', LEA: 'Лизинг', DEP: 'Депозит', GAR: 'Гарантии', FACTORING: 'Факторинг', RKO: 'РКО', ZPP: 'Зарплатный проект', FOREIGN_TRADE: 'Внешнеэкономическая деятельность',
	}

	const sizes: Record< string, string > = { large: 'крупный', medium: 'средний', small: 'малый' }
	const ownership: Record< string, string > = { private: 'частная', state: 'государственная', foreign_capital: 'иностранный капитал' }
	const directions: Record< string, string > = { threat: 'Угрозы', opportunity: 'Возможности', mixed: 'Смешанные', neutral: 'Нейтральные' }
	const tiers: Record< string, string > = { critical: 'Критичные', high: 'Высокие', show: 'Показывать', low: 'Фон' }

	const stat = ( text: string, value: string ): Inline => ( { kind: 'stat', text, value } )
	const percent = ( share: number ) => `${ ( share * 100 ).toFixed( share < 0.1 ? 1 : 0 ) }%`
	const rub = ( mln: number ) => `${ Math.round( mln ).toLocaleString( 'ru-RU' ) } млн ₽`

	// окно «Моя компания»: описание, теги по новой системе, табличные данные, контрагенты, статистика новостей, факты профиля
	export class $bog_agentalfa_alfa_web_business_profile extends $.$bog_agentalfa_alfa_web_business_profile {

		override opened() {
			return this.client().profile_open()
		}

		override parts() {
			return this.opened() ? [ this.Box() ] : []
		}

		override close() {
			this.client().profile_open( false )
		}

		company_id() {
			return this.client().company_id()
		}

		@ $mol_mem
		data() {
			return this.client().json< Company >( `/companies/${ encodeURIComponent( this.company_id() ) }` )
		}

		override title() {
			return this.data().name
		}

		override narrative() {
			return this.data().narrative
		}

		override blocks(): Block[] {
			switch( this.tab() ) {
				case 'tags': return this.tags_blocks()
				case 'data': return this.data_blocks()
				case 'cp': return this.cp_blocks()
				case 'news': return this.news_blocks()
				case 'facts': return this.facts_blocks()
				default: return this.about_blocks()
			}
		}

		about_blocks(): Block[] {
			const data = this.data()
			const derived = data.raw.derived ?? {}
			const tags = data.tags
			return [
				{ kind: 'p', items: [
					stat( 'Выручка', derived.revenue_mln_rub ? rub( derived.revenue_mln_rub ) : '—' ),
					stat( 'Отрасль', ( tags.okved_sections ?? [] ).map( s => sections[ s ] ?? s ).join( ', ' ) || '—' ),
					stat( 'Масштаб', sizes[ tags.size ?? '' ] ?? tags.size ?? '—' ),
					stat( 'Собственность', ownership[ tags.ownership ?? '' ] ?? tags.ownership ?? '—' ),
					stat( 'Регион', ( tags.regions ?? [] ).join( ', ' ) || '—' ),
				] },
				{ kind: 'p', items: [ 'Продукты банка:', ... ( tags.products ?? [] ).map( p => ( { kind: 'tag', text: products[ p ] ?? p, tone: 'co' } as Inline ) ) ] },
				... ( tags.trade_countries ?? [] ).length ? [ { kind: 'p', items: [ 'Страны ВЭД:', ... tags.trade_countries!.map( c => ( { kind: 'tag', text: c, tone: '' } as Inline ) ) ] } as Block ] : [],
				{ kind: 'view', view: this.Narrative() },
			]
		}

		// теги по новой системе (SPEC_tags): фиксированные, унаследованные, SPECIAL
		tags_blocks(): Block[] {
			try {
				return $bog_agentalfa_alfa_web_tags_blocks_or_wait( this.client().api().live< any >( `/companies/${ encodeURIComponent( this.company_id() ) }/tags` ) )
			} catch( error: any ) {
				$mol_fail_catch( error )
				return [ { kind: 'alert', text: `Теги по новой системе недоступны: ${ error.message }` } ]
			}
		}

		// сырые табличные данные из кабинета банка со справочником полей
		data_blocks(): Block[] {
			const raw = this.data().raw
			const dictionary = raw.dictionary ?? {}
			const derived = Object.entries( raw.derived ?? {} )
			return [
				{ kind: 'section', title: 'Рассчитанные показатели', blocks: [
					{ kind: 'table', head: [ 'Показатель', 'Значение' ], rows: derived.map( ( [ key, value ] ) => ( { cells: [ [ key ], [ String( value ?? '—' ) ] ] } ) ) },
				] },
				{ kind: 'section', title: `Данные банка (${ Object.keys( raw.row ).length } полей)`, blocks: [
					{ kind: 'table', head: [ 'Поле', 'Значение', 'Что это' ], rows: Object.entries( raw.row ).map( ( [ key, value ] ) => ( {
						cells: [ [ { kind: 'text', text: key, style: 'mono' } as Inline ], [ String( value ?? '—' ) ], [ { kind: 'text', text: dictionary[ key ] ?? '', style: 'muted' } as Inline ] ],
					} ) ) },
				] },
			]
		}

		shares( map: Record< string, number > | undefined ): Block {
			const rows = Object.entries( map ?? {} ).sort( ( a, b ) => b[ 1 ] - a[ 1 ] ).slice( 0, 8 )
			const max = rows[ 0 ]?.[ 1 ] ?? 1
			return { kind: 'table', head: [ 'Отрасль контрагентов', 'Доля оборота' ], rows: rows.map( ( [ key, share ] ) => ( {
				cells: [ [ sections[ key ] ?? key ], [ { kind: 'bar', value: share, max, label: percent( share ), width: 220 } as Inline ] ],
			} ) ) }
		}

		cp_blocks(): Block[] {
			const cp = this.data().counterparties
			return [
				{ kind: 'p', items: [
					stat( 'Поставщиков', String( cp.n_suppliers ?? '—' ) ),
					stat( 'Покупателей', String( cp.n_buyers ?? '—' ) ),
					stat( 'Крупнейший контрагент', cp.top_counterparty_share != null ? percent( cp.top_counterparty_share ) : '—' ),
					stat( 'Контрагенты с ВЭД', cp.share_counterparties_with_fts != null ? percent( cp.share_counterparties_with_fts ) : '—' ),
				] },
				{ kind: 'section', title: 'Поставщики по отраслям', blocks: [ this.shares( cp.suppliers_by_okved ) ] },
				{ kind: 'section', title: 'Покупатели по отраслям', blocks: [ this.shares( cp.buyers_by_okved ) ] },
				{ kind: 'p', style: 'muted', items: [ 'Доли — по платёжным данным банка; через эти отрасли события могут задевать бизнес косвенно.' ] },
			]
		}

		stats() {
			return this.client().api().live< Stats >( `/client/${ encodeURIComponent( this.company_id() ) }/stats` )
		}

		// статистика новостей компании: что отобрано, что разобрано, сколько важного
		news_blocks(): Block[] {
			let s: Stats
			try {
				s = this.stats()
			} catch( error: any ) {
				$mol_fail_catch( error )
				return [ { kind: 'alert', text: 'Статистика новостей пока недоступна.' } ]
			}
			return [
				{ kind: 'p', items: [
					stat( 'Сюжетов отобрано', String( s.stories ) ),
					stat( 'Разобрано', String( s.analyzed ) ),
					stat( 'Глубоко', String( s.deep ) ),
					stat( 'Уведомлений', String( s.notifications ) ),
				] },
				... Object.keys( s.directions ).length ? [ { kind: 'p', items: [ 'По характеру:', ... Object.entries( s.directions ).map( ( [ key, n ] ) => ( { kind: 'tag', text: `${ directions[ key ] ?? key }: ${ n }`, tone: key === 'threat' ? 'warn' : 'co' } as Inline ) ) ] } as Block ] : [],
				... Object.keys( s.tiers ).length ? [ { kind: 'p', items: [ 'По важности:', ... Object.entries( s.tiers ).map( ( [ key, n ] ) => ( { kind: 'tag', text: `${ tiers[ key ] ?? key }: ${ n }`, tone: '' } as Inline ) ) ] } as Block ] : [],
				{ kind: 'section', title: 'Главные сюжеты', blocks: s.top.length
					? s.top.map( x => ( { kind: 'p', items: [ x.title ] } as Block ) )
					: [ { kind: 'p', style: 'muted', items: [ 'Разобранных сюжетов пока нет — подборка готовится.' ] } as Block ] },
				{ kind: 'p', style: 'muted', items: [ s.updated ? `Последнее обновление анализа: ${ s.updated.slice( 0, 16 ).replace( 'T', ' ' ) }` : 'Анализ ещё не запускался.' ] },
			]
		}

		facts_blocks(): Block[] {
			return this.data().facts.map( fact => ( { kind: 'p', items: [ fact.statement ] } as Block ) )
		}

	}

}
