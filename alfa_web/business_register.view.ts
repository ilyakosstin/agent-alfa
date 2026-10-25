namespace $.$$ {

	type Candidate = { id: string, okved: string, okved_name: string, revenue_bln_rub: number, region: string, imported: boolean }
	type Preview = {
		synthetic_id: string, name: string, login: string, facts: string[], answers: Record< string, any >,
		notes: Record< string, string >, locked: string[], registered: { login: string, name: string } | null,
		summary: {
			industry: string, okved: string, sector: string, region: string, city: string, revenue_bln_rub: number, size: string,
			age_years: string, workers: string, stage: string, products: string[], trade_countries: string[],
			suppliers: { name: string, share: number }[], buyers: { name: string, share: number }[], group_size: number, linked_by_people: number,
		}
	}

	const tr: Record< string, string > = Object.fromEntries( 'абвгдеёжзийклмнопрстуфхцчшщъыьэюя'.split( '' ).map( ( ch, i ) => [ ch,
		[ 'a', 'b', 'v', 'g', 'd', 'e', 'e', 'zh', 'z', 'i', 'y', 'k', 'l', 'm', 'n', 'o', 'p', 'r', 's', 't', 'u', 'f', 'h', 'ts', 'ch', 'sh', 'sch', '', 'y', '', 'e', 'yu', 'ya' ][ i ] ] ) )

	/** Логин из названия, как на сервере (store.slug): «СтройАльянс Групп» → stroyalyans-grupp. */
	export function $bog_agentalfa_alfa_web_business_register_slug( text: string ) {
		return [ ... text.replace( /\(.*?\)/g, '' ).toLowerCase() ].map( ch => tr[ ch ] ?? ch ).join( '' )
			.replace( /[^a-z0-9]+/g, '-' ).replace( /^-+|-+$/g, '' ).slice( 0, 40 )
	}

	const steps = [ 'Компания', 'Ваш бизнес', 'Уточнения', 'Роли и вход' ]
	const pct = ( x: number ) => `${ Math.round( x * 100 ) }%`

	/** Регистрация: Synthetic ID из данных кейса → что мы знаем о бизнесе → описание и анкета (ответы из данных заблокированы) → роли и логин. */
	export class $bog_agentalfa_alfa_web_business_register extends $.$bog_agentalfa_alfa_web_business_register {

		@ $mol_mem
		step( next?: number ) {
			return next ?? 0
		}

		@ $mol_mem
		sid( next?: string ) {
			return next ?? ''
		}

		@ $mol_mem
		error( next?: string ) {
			return next ?? ''
		}

		override rows() {
			const head = [ this.Brand(), this.Steps(), this.Title(), this.Hint() ]
			const tail = [ ... this.error() ? [ this.Error() ] : [], this.Nav() ]
			switch( this.step() ) {
				case 0: return [ ... head, this.Query(), this.Candidates(), ... tail ]
				case 1: return [ ... head, this.Tiles(), this.Facts(), ... tail ]
				case 2: return [ ... head, this.Name_label(), this.Name(), this.Description_label(), this.Description(), this.Questions(), this.More(), ... tail ]
				default: return [ ... head, this.Presets(), this.Customs(), this.Custom_add(), this.Login_label(), this.Login(), ... tail ]
			}
		}

		override steps() {
			return steps.map( ( _, index ) => this.Step( index ) )
		}

		override step_title( index: number ) {
			return `${ index + 1 }. ${ steps[ index ] }`
		}

		override step_state( index: number ) {
			return index < this.step() ? 'done' : index === this.step() ? 'current' : ''
		}

		override title() {
			return [ 'Выберите компанию', 'Вот что мы знаем о вашем бизнесе', 'Расскажите подробнее', 'Кто будет пользоваться' ][ this.step() ]
		}

		override hint() {
			return [
				'В Альфа-Бизнесе данные компании подтягиваются сами. Для демо выберите компанию из данных кейса — по ней определятся отрасль, масштаб, продукты банка и контрагенты.',
				'Это данные банка — их не нужно вводить. Если это не вы, вернитесь и выберите другую компанию.',
				'Ответы, которые следуют из данных банка, уже заполнены и не меняются. Остальное уточните — по анкете агент понимает, какие новости вам важны.',
				'Для каждой роли агент по-своему отбирает и объясняет события. Вход — по логину компании и роли, без пароля.',
			][ this.step() ]
		}

		// ---------------------------------------------------------------- шаг 1: Synthetic ID

		@ $mol_mem
		candidate_data() {
			try {
				const q = encodeURIComponent( this.query().trim() )
				return { list: this.client().json< Candidate[] >( `/dataset/companies?min_revenue_bln=15&limit=40&q=${ q }` ), error: '' }
			} catch( error: any ) {
				$mol_fail_catch( error )
				return { list: [] as Candidate[], error: 'Данные кейса (CSV) на сервере не загружены — регистрация по Synthetic ID недоступна.' }
			}
		}

		candidate_list() {
			return this.candidate_data().list
		}

		override candidates_empty() {
			return this.candidate_data().error || 'Ничего не нашлось.'
		}

		override candidates() {
			return this.candidate_list().map( ( _, index ) => this.Candidate( index ) )
		}

		override candidate_name( index: number ) {
			const c = this.candidate_list()[ index ]
			return c.okved_name
		}

		override candidate_meta( index: number ) {
			const c = this.candidate_list()[ index ]
			return [ c.id, c.region, `${ c.revenue_bln_rub } млрд ₽`, ... c.imported ? [ 'уже зарегистрирована' ] : [] ].join( ' · ' )
		}

		override candidate_free( index: number ) {
			return !this.candidate_list()[ index ].imported
		}

		override pick( index: number ) {
			this.sid( this.candidate_list()[ index ].id )
			this.answers( null )
			this.error( '' )
			this.step( 1 )
		}

		// ---------------------------------------------------------------- шаг 2: что мы знаем

		preview() {
			return this.client().json< Preview >( `/register/preview/${ encodeURIComponent( this.sid() ) }` )
		}

		tile_list() {
			const s = this.preview().summary
			const top = ( list: { name: string, share: number }[] ) => list.map( x => `${ x.name } ${ pct( x.share ) }` ).join( ', ' ) || 'нет данных'
			return [
				[ 'Отрасль', `${ s.industry } (ОКВЭД ${ s.okved })` ],
				[ 'Регион', [ s.region, s.city ].filter( Boolean ).join( ', ' ) ],
				[ 'Масштаб', `${ s.revenue_bln_rub } млрд ₽ выручки · ${ s.size }` ],
				[ 'Стадия', [ s.stage, s.age_years ? `${ s.age_years } лет` : '', s.workers ? `${ s.workers } сотрудников` : '' ].filter( Boolean ).join( ' · ' ) ],
				[ 'Продукты Альфа-Банка', s.products.join( ', ' ) || 'нет' ],
				[ 'Внешняя торговля', s.trade_countries.join( ', ' ) || 'не ведёт' ],
				[ 'Поставщики', top( s.suppliers ) ],
				[ 'Покупатели', top( s.buyers ) ],
				... s.group_size || s.linked_by_people ? [ [ 'Связи', `группа: ${ s.group_size } компаний · через общих физлиц: ${ s.linked_by_people }` ] ] : [],
			]
		}

		override tiles() {
			return this.tile_list().map( ( _, index ) => this.Tile( index ) )
		}

		override tile_title( index: number ) {
			return this.tile_list()[ index ][ 0 ]
		}

		override tile_value( index: number ) {
			return this.tile_list()[ index ][ 1 ]
		}

		override facts_title() {
			return `Все факты из данных банка (${ this.preview().facts.length })`
		}

		override facts() {
			return this.preview().facts.map( ( _, index ) => this.Fact( index ) )
		}

		override fact( index: number ) {
			return this.preview().facts[ index ]
		}

		// ---------------------------------------------------------------- шаг 3: описание и анкета

		@ $mol_mem
		answers( next?: Record< string, any > | null ) {
			return next ?? { ... this.preview().answers }
		}

		questionnaire() {
			return this.client().json< { questions: any[], tags: $bog_agentalfa_alfa_web_questionnaire_tag[] } >( '/register/questionnaire' )
		}

		shown_questions() {
			return this.questionnaire().questions.filter( q => q.type !== 'text' && ( this.more() || q.tier === 'core' ) )
		}

		override questions() {
			const p = this.preview()
			const tags = this.questionnaire().tags
			return this.shown_questions().map( q => $bog_agentalfa_alfa_web_questionnaire_block( q, this.answers()[ q.id ],
				next => this.answers( { ... this.answers(), [ q.id ]: next } ), tags, { note: p.notes[ q.id ], locked: p.locked.includes( q.id ) } ) )
		}

		override more_title() {
			const n = this.questionnaire().questions.filter( q => q.tier !== 'core' && q.type !== 'text' ).length
			return `Уточняющие вопросы (${ n }) — чем больше ответов, тем точнее подборка`
		}

		missing() {
			const a = $bog_agentalfa_alfa_web_questionnaire_clean( this.answers() )
			return this.questionnaire().questions.filter( q => q.required && q.type !== 'text' && a[ q.id ] === undefined )
		}

		// ---------------------------------------------------------------- шаг 4: роли и логин

		preset_list() {
			return this.client().json< { preset: string, title: string, description: string }[] >( '/roles/presets' )
		}

		override presets() {
			return this.preset_list().map( ( _, index ) => this.Preset( index ) )
		}

		@ $mol_mem_key
		override preset_on( index: number, next?: boolean ) {
			return next ?? [ 'ceo', 'cfo' ].includes( this.preset_list()[ index ].preset )
		}

		override preset_title( index: number ) {
			return this.preset_list()[ index ].title
		}

		override preset_text( index: number ) {
			return this.preset_list()[ index ].description
		}

		@ $mol_mem
		custom_list( next?: { title: string, description: string }[] ) {
			return next ?? []
		}

		override customs() {
			return this.custom_list().map( ( _, index ) => this.Custom( index ) )
		}

		override custom_title( index: number, next?: string ) {
			if( next !== undefined ) this.custom_list( this.custom_list().map( ( c, i ) => i === index ? { ... c, title: next } : c ) )
			return this.custom_list()[ index ]?.title ?? ''
		}

		override custom_text( index: number, next?: string ) {
			if( next !== undefined ) this.custom_list( this.custom_list().map( ( c, i ) => i === index ? { ... c, description: next } : c ) )
			return this.custom_list()[ index ]?.description ?? ''
		}

		override custom_drop( index: number ) {
			this.custom_list( this.custom_list().filter( ( _, i ) => i !== index ) )
		}

		override custom_add() {
			this.custom_list( [ ... this.custom_list(), { title: '', description: '' } ] )
		}

		roles() {
			return [
				... this.preset_list().filter( ( _, index ) => this.preset_on( index ) ).map( p => ( { preset: p.preset } ) ),
				... this.custom_list().filter( c => c.title.trim() ).map( c => ( { preset: 'other', title: c.title.trim(), description: c.description.trim() } ) ),
			]
		}

		@ $mol_mem
		override login( next?: string ) {
			return next ?? ( $bog_agentalfa_alfa_web_business_register_slug( this.name() ) || ( this.sid() ? this.preview().login : '' ) )
		}

		// ---------------------------------------------------------------- навигация

		override nav() {
			return [ this.step() ? this.Back() : this.To_login(), ... this.step() ? [ this.Next() ] : [] ]
		}

		override back() {
			this.error( '' )
			this.step( this.step() - 1 )
		}

		override next_title() {
			return [ '', 'Да, это мы', 'Далее', 'Зарегистрировать' ][ this.step() ]
		}

		override next_enabled() {
			if( this.step() === 2 ) return this.name().trim().length > 1
			if( this.step() === 3 ) return this.roles().length > 0 && this.login().trim().length > 1
			return true
		}

		override next() {
			this.error( '' )
			if( this.step() === 2 ) {
				const missing = this.missing()
				if( missing.length ) return this.error( `Осталось обязательных вопросов: ${ missing.length }. Первый — «${ missing[ 0 ].text }»` )
			}
			if( this.step() < 3 ) return this.step( this.step() + 1 )
			$mol_wire_async( this ).submit()
		}

		submit() {
			try {
				const res = this.client().post< { id: string, login: string, roles: { key: string }[] } >( '/register', {
					synthetic_id: this.sid(), login: this.login().trim().toLowerCase(), name: this.name().trim(),
					description: this.description().trim(), answers: $bog_agentalfa_alfa_web_questionnaire_clean( this.answers() ), roles: this.roles(),
				} )
				this.client().enter( res.login, res.id, res.roles[ 0 ].key )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.error( error.message )
			}
		}

	}

}
