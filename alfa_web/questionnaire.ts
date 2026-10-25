namespace $ {

	type Inline = $bog_agentalfa_alfa_web_doc_inline
	type Block = $bog_agentalfa_alfa_web_doc_block

	export type $bog_agentalfa_alfa_web_questionnaire_tag = { id: string, facet: string, name: string, depth: number }

	/** Текст ответа для показа (заблокированные вопросы регистрации, сводки). */
	export function $bog_agentalfa_alfa_web_questionnaire_value( q: any, value: any, tags: $bog_agentalfa_alfa_web_questionnaire_tag[] ) {
		if( value == null || value === '' ) return '—'
		const label = ( v: string ) => ( q.options ?? [] ).find( ( o: any ) => o.value === v )?.label ?? tags.find( t => t.id === v )?.name ?? v
		if( q.type === 'single' ) return label( value )
		if( q.type === 'multi' ) return value.map( label ).join( ', ' )
		if( q.type === 'shares' ) return Object.entries( value ).map( ( [ k, v ] ) => `${ label( k ) } ${ v }%` ).join( ', ' )
		if( q.type === 'tags' ) return value.map( ( c: any ) => typeof c === 'string' ? label( c ) : `${ label( c.tag ) }${ c.share != null ? ` ${ c.share }%` : '' }` ).join( ', ' )
		return String( value )
	}

	/** Вопрос анкеты (../news_rating/resources/questionnaire.json) как блок документа: ответ — кнопками, долями, тегами или текстом. */
	export function $bog_agentalfa_alfa_web_questionnaire_block( q: any, value: any, set: ( next: any ) => void, tags: $bog_agentalfa_alfa_web_questionnaire_tag[],
		extra: { note?: string, locked?: boolean, ids?: boolean } = {} ): Block {
		const options: any[] = q.options ?? []
		const text = ( t: string, style?: 'muted' | 'ok' | 'warn' ): Inline => ( { kind: 'text', text: t, style } )
		let items: Inline[]
		if( extra.locked ) {
			items = [ { kind: 'tag', text: 'из данных банка', tone: 'co' }, text( $bog_agentalfa_alfa_web_questionnaire_value( q, value, tags ) ) ]
		} else if( q.type === 'single' ) {
			items = options.map( o => ( { kind: 'button', text: `${ value === o.value ? '● ' : '' }${ o.label }`, major: value === o.value, click: () => set( value === o.value ? undefined : o.value ) } as Inline ) )
		} else if( q.type === 'multi' ) {
			const cur: string[] = value ?? []
			items = options.map( o => ( { kind: 'button', text: `${ cur.includes( o.value ) ? '✓ ' : '' }${ o.label }`, major: cur.includes( o.value ),
				click: () => set( cur.includes( o.value ) ? cur.filter( x => x !== o.value ) : [ ... cur, o.value ] ) } as Inline ) )
		} else if( q.type === 'shares' ) {
			const cur: Record< string, number > = value ?? {}
			const total = Object.values( cur ).reduce( ( a, b ) => a + ( Number( b ) || 0 ), 0 )
			items = [
				... options.flatMap( o => [ text( o.label ), { kind: 'number', value: cur[ o.value ] ?? 0, set: next => set( { ... cur, [ o.value ]: next } ) } as Inline ] ),
				text( `сумма: ${ total }% (нужно 100%)`, Math.abs( total - 100 ) <= 5 ? 'ok' : 'warn' ),
			]
		} else if( q.type === 'tags' ) {
			const cur: any[] = value ?? []
			const facet_tags = tags.filter( t => q.facets.includes( t.facet ) )
			items = [
				... cur.flatMap( ( c, i ) => [
					{ kind: 'tag', text: tags.find( t => t.id === ( c.tag ?? c ) )?.name ?? c.tag ?? c } as Inline,
					... q.with_role ? [ { kind: 'select', value: c.role ?? 'INPUT', options: { INPUT: 'покупаем', OUTPUT: 'продаём' },
						set: next => set( cur.map( ( x, j ) => j === i ? { ... x, role: next } : x ) ) } as Inline ] : [],
					... q.with_share ? [ { kind: 'number', value: c.share ?? 0, set: next => set( cur.map( ( x, j ) => j === i ? { ... x, share: next } : x ) ) } as Inline ] : [],
					{ kind: 'button', text: '×', click: () => set( cur.filter( ( _, j ) => j !== i ) ) } as Inline,
				] ),
				... cur.length < ( q.max_choices ?? 99 ) ? [ { kind: 'select', value: '', set: next => next && set( [ ... cur,
					q.with_role || q.with_share ? { tag: next, ... q.with_role ? { role: 'INPUT' } : {}, ... q.with_share ? { share: 100 } : {} } : next ] ),
					options: { '': '+ добавить…', ... Object.fromEntries( facet_tags.map( t => [ t.id, `${ '· '.repeat( Math.max( 0, t.depth - 1 ) ) }${ t.name }` ] ) ) } } as Inline ] : [],
			]
		} else {
			items = [ { kind: 'textarea', value: value ?? '', set: next => set( next ) } ]
		}
		const help = extra.note ?? q.help
		return { kind: 'section', title: q.text, tools: extra.ids ? [ text( `${ q.id }${ q.required ? ' · обязательный' : '' }`, 'muted' ) ] : q.required && !extra.locked ? [ text( 'обязательный', 'muted' ) ] : [], blocks: [
			... help ? [ { kind: 'p', style: 'muted', items: [ help ] } as Block ] : [],
			{ kind: 'p', items },
		] }
	}

	/** Ответы без пустых значений — так их принимает API. */
	export function $bog_agentalfa_alfa_web_questionnaire_clean( answers: Record< string, any > ) {
		return Object.fromEntries( Object.entries( answers ).filter( ( [ , v ] ) =>
			v !== '' && v != null && !( Array.isArray( v ) && !v.length ) && !( typeof v === 'object' && !Array.isArray( v ) && !Object.keys( v ).length ) ) )
	}

}
