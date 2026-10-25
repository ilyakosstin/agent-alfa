namespace $ {

	type Block = $bog_agentalfa_alfa_web_doc_block
	type Inline = $bog_agentalfa_alfa_web_doc_inline
	type Role = { key: string, title: string, description: string, preset: string }
	type Draft = {
		name: string, login: string, description: string, narrative: string, roles: Role[], answers: Record< string, any >,
		facts: string, tags: string, counterparties: string,
	}

	/** Правка компании в консоли: название, логин, описание, роли, анкета рейтинга и профиль (narrative, факты, теги, контрагенты — JSON). */
	export class $bog_agentalfa_alfa_web_company_edit extends $bog_agentalfa_alfa_web_doc {

		api() {
			return null as any as $bog_agentalfa_alfa_web_api
		}

		id() {
			return ''
		}

		data() {
			return this.api().company( this.id() ) as any
		}

		@ $mol_mem
		draft( next?: Draft | null ): Draft {
			if( next ) return next
			const d = this.data()
			const j = ( v: unknown ) => JSON.stringify( v, null, 2 )
			return {
				name: d.name, login: d.login ?? '', description: d.description ?? '', narrative: d.narrative,
				roles: ( d.roles ?? [] ).map( ( r: Role ) => ( { ... r } ) ), answers: { ... d.answers ?? {} },
				facts: j( d.facts ), tags: j( d.tags ), counterparties: j( d.counterparties ),
			}
		}

		patch( part: Partial< Draft > ) {
			this.draft( { ... this.draft(), ... part } )
			this.saved( '' )
		}

		@ $mol_mem
		error( next?: string ) {
			return next ?? ''
		}

		@ $mol_mem
		saved( next?: string ) {
			return next ?? ''
		}

		@ $mol_mem
		more( next?: boolean ) {
			return next ?? false
		}

		presets() {
			return this.api().json< { preset: string, title: string, description: string }[] >( '/roles/presets' )
		}

		questionnaire() {
			return this.api().json< { questions: any[], tags: $bog_agentalfa_alfa_web_questionnaire_tag[] } >( '/register/questionnaire' )
		}

		refresh_lists() {
			this.api().reload( '/companies' )
			this.api().reload( `/companies/${ encodeURIComponent( this.id() ) }` )
		}

		save() {
			this.error( '' )
			try {
				const d = this.draft()
				const parse = ( text: string, what: string ) => {
					try { return JSON.parse( text ) } catch { throw new Error( `${ what }: неверный JSON` ) }
				}
				this.api().send( 'PUT', `/companies/${ encodeURIComponent( this.id() ) }`, {
					name: d.name, login: d.login, description: d.description, narrative: d.narrative,
					roles: d.roles.map( r => ( { ... r, key: r.key || undefined } ) ),
					answers: $bog_agentalfa_alfa_web_questionnaire_clean( d.answers ),
					facts: parse( d.facts, 'Факты' ), tags: parse( d.tags, 'Теги' ), counterparties: parse( d.counterparties, 'Контрагенты' ),
				} )
				this.refresh_lists()
				this.draft( null )
				this.saved( 'Сохранено. Профиль рейтинга пересоберётся в ближайшем цикле фоновой обработки.' )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.error( error.message )
			}
		}

		remove() {
			this.error( '' )
			try {
				this.api().send( 'DELETE', `/companies/${ encodeURIComponent( this.id() ) }` )
				this.api().reload( '/companies' )
				this.$.$mol_state_arg.go( { section: 'companies', company: null } )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.error( error.message )
			}
		}

		role_blocks(): Block[] {
			const d = this.draft()
			const presets = this.presets()
			const set = ( i: number, part: Partial< Role > ) => this.patch( { roles: d.roles.map( ( r, j ) => j === i ? { ... r, ... part } : r ) } )
			return [
				{ kind: 'table', head: [ 'Ключ', 'Название', 'Чем занимается, что важно', 'Пресет скоринга', '' ], rows: d.roles.map( ( r, i ) => ( { cells: [
					[ { kind: 'string', value: r.key, set: next => set( i, { key: next } ), hint: 'авто' } ],
					[ { kind: 'string', value: r.title, set: next => set( i, { title: next } ) } ],
					[ { kind: 'textarea', value: r.description, set: next => set( i, { description: next } ) } ],
					[ { kind: 'select', value: r.preset, options: Object.fromEntries( presets.map( p => [ p.preset, p.title ] ) ), set: next => set( i, { preset: next } ) } ],
					[ { kind: 'button', text: '×', click: () => this.patch( { roles: d.roles.filter( ( _, j ) => j !== i ) } ) } ],
				] as Inline[][] } ) ) },
				{ kind: 'p', items: [
					{ kind: 'select', value: '', options: { '': '+ роль из пресета…', ... Object.fromEntries( presets.map( p => [ p.preset, p.title ] ) ) },
						set: next => next && this.patch( { roles: [ ... d.roles, { key: '', preset: next, title: presets.find( p => p.preset === next )!.title, description: presets.find( p => p.preset === next )!.description } ] } ) },
				] },
			]
		}

		override blocks(): Block[] {
			const d = this.draft()
			const data = this.data()
			const q = this.questionnaire()
			const shown = q.questions.filter( x => this.more() || x.tier === 'core' )
			return [
				{ kind: 'p', style: 'muted', items: [ `Хранится в базе (${ data.origin ?? '' }${ data.synthetic_id ? `, Synthetic ID ${ data.synthetic_id }` : '' }). Вход на экран клиента — по логину и роли, без пароля.` ] },
				... this.error() ? [ { kind: 'alert', text: this.error() } as Block ] : [],
				... this.saved() ? [ { kind: 'p', items: [ { kind: 'text', text: this.saved(), style: 'ok' } ] } as Block ] : [],
				{ kind: 'section', title: 'Компания', blocks: [
					{ kind: 'p', items: [ 'Название', { kind: 'string', value: d.name, set: next => this.patch( { name: next } ) } ] },
					{ kind: 'p', items: [ 'Логин', { kind: 'string', value: d.login, set: next => this.patch( { login: next } ) } ] },
					{ kind: 'p', items: [ 'Описание со слов компании', { kind: 'textarea', value: d.description, set: next => this.patch( { description: next } ) } ] },
				] },
				{ kind: 'section', title: `Роли (${ d.roles.length })`, blocks: this.role_blocks() },
				{ kind: 'section', title: 'Анкета свойств бизнеса', tools: [ { kind: 'check', text: 'уточняющие вопросы', checked: this.more(), set: next => this.more( next ) } ], blocks:
					shown.map( x => $bog_agentalfa_alfa_web_questionnaire_block( x, d.answers[ x.id ], next => this.patch( { answers: { ... d.answers, [ x.id ]: next } } ), q.tags, { ids: true } ) ) },
				{ kind: 'expander', title: 'Профиль для агента: описание, факты, теги, контрагенты', blocks: [
					{ kind: 'p', items: [ 'Описание (Markdown)', { kind: 'textarea', value: d.narrative, set: next => this.patch( { narrative: next } ) } ] },
					{ kind: 'p', items: [ 'Факты (JSON)', { kind: 'textarea', value: d.facts, set: next => this.patch( { facts: next } ) } ] },
					{ kind: 'p', items: [ 'Теги (JSON)', { kind: 'textarea', value: d.tags, set: next => this.patch( { tags: next } ) } ] },
					{ kind: 'p', items: [ 'Контрагенты (JSON)', { kind: 'textarea', value: d.counterparties, set: next => this.patch( { counterparties: next } ) } ] },
				] },
				{ kind: 'p', style: 'between', items: [
					{ kind: 'button', major: true, text: 'Сохранить', click: () => $mol_wire_async( this ).save() },
					{ kind: 'button', text: 'Отменить правки', click: () => { this.draft( null ); this.error( '' ) } },
					{ kind: 'button', text: 'Удалить компанию', click: () => $mol_wire_async( this ).remove() },
				] },
			]
		}

	}

}
