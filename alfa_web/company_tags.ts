namespace $ {

	type Inline = $bog_agentalfa_alfa_web_doc_inline
	type Block = $bog_agentalfa_alfa_web_doc_block

	export const $bog_agentalfa_alfa_web_tags_facets: Record< string, string > = {
		industry: 'Отрасль', sales_model: 'Модель продаж', supply_chain: 'Цепочка поставок', finance: 'Финансы', stage: 'Стадия',
		scale_group: 'Масштаб и структура', ownership: 'Собственность', regulation: 'Регулирование', geography: 'География',
	}

	const text = ( value: unknown, style?: 'muted' | 'mono' | 'b' | 'small' ): Inline => ( { kind: 'text', text: String( value ?? '—' ), style } )
	const tag = ( value: string, tone = '', hint?: string ): Inline => ( { kind: 'tag', text: value, tone, hint } )

	const by_facet = ( rows: any[] ) => {
		const out: Record< string, any[] > = {}
		for( const row of rows ) ( out[ row.facet ] ||= [] ).push( row )
		return out
	}

	export function $bog_agentalfa_alfa_web_tags_blocks( t: any ): Block[] {
		const facets = $bog_agentalfa_alfa_web_tags_facets
		const fixed = by_facet( t.fixed )
		const inherited = by_facet( t.inherited )
		const implied = by_facet( t.implied )
		const facet_ids = Object.keys( facets ).filter( id => fixed[ id ] || inherited[ id ] )
		return [
			{ kind: 'p', style: 'muted', items: [ `Теги по SPEC_tags.md · профиль ${ t.company_id } v${ t.profile_version } · набор рейтинга «${ t.dataset }». Эти теги сравниваются с тегами сюжета в канале R_tag (эмбеддинги + NLI, без LLM).` ] },
			... t.profile_sentence ? [ { kind: 'p', style: 'claim', items: [ tag( 'профиль', 'co' ), t.profile_sentence ] } as Block ] : [],
			{ kind: 'section', title: `Фиксированные теги (${ t.fixed.length }) и унаследованные от предков (${ t.inherited.length })`, blocks: [
				... facet_ids.length ? facet_ids.map( id => ( { kind: 'p', items: [
					text( facets[ id ], 'b' ),
					... ( fixed[ id ] ?? [] ).map( ( x: any ) => tag( x.code, 'co', x.description ) ),
					... ( inherited[ id ] ?? [] ).map( ( x: any ) => tag( x.code, '', `унаследован от предка: ${ x.description }` ) ),
				] } as Block ) ) : [ { kind: 'p', style: 'muted', items: [ 'нет' ] } as Block ],
				{ kind: 'p', style: 'muted', items: [ 'Зелёные — теги компании, серые — их предки по иерархии (у новости предки не добавляются). Описание тега — во всплывающей подсказке.' ] },
			] },
			{ kind: 'section', title: `SPECIAL — свойства вне словаря (${ t.specials.length })`, blocks: [
				... t.specials.length ? t.specials.flatMap( ( s: any ) => [
					{ kind: 'p', style: 'claim', items: [ tag( 'SPECIAL', 'ai' ), s.text, text( s.origin, 'muted' ) ] } as Block,
					{ kind: 'p', items: [
						text( s.implied.length ? 'выводит теги:' : 'выводимых тегов нет', 'muted' ),
						... s.implied.map( ( x: any ) => tag( `${ x.code } ${ x.p.toFixed( 2 ) }`, 'co', x.description ) ),
					] } as Block,
				] ) : [ { kind: 'p', style: 'muted', items: [ 'нет' ] } as Block ],
				... t.rejected_specials.length ? [
					{ kind: 'h', text: 'Отклонены проверкой формата (не учитываются в рейтинге)' } as Block,
					... t.rejected_specials.map( ( r: any ) => ( { kind: 'p', items: [ tag( r.reason_text, 'warn' ), text( r.text, 'muted' ) ] } as Block ) ),
				] : [],
			] },
			{ kind: 'section', title: `Выводимые теги SPECIAL (${ t.implied.length })`, blocks: [
				... t.implied.length ? Object.entries( implied ).map( ( [ id, rows ] ) => ( { kind: 'p', items: [
					text( facets[ id ] ?? id, 'b' ),
					... rows.map( ( x: any ) => tag( `${ x.code } ${ x.p.toFixed( 2 ) }`, '', x.description ) ),
				] } as Block ) ) : [ { kind: 'p', style: 'muted', items: [ 'нет' ] } as Block ],
			] },
			{ kind: 'expander', title: `Описание компании по предложениям (${ t.description_sentences.length })`, blocks: t.description_sentences.map( ( s: string ) => ( { kind: 'p', items: [ s ] } as Block ) ) },
			{ kind: 'expander', title: `Откуда: теги анкеты старой системы (${ t.bridged_from.length })`, blocks: [
				{ kind: 'p', style: 'muted', items: [ 'Анкета и разметка пока дают теги старого словаря; мост переводит их в теги нового (часть — в SPECIAL).' ] },
				{ kind: 'p', items: t.bridged_from.map( ( x: string ) => tag( x, '' ) ) },
			] },
		]
	}

	export function $bog_agentalfa_alfa_web_tags_blocks_or_wait( data: any ): Block[] {
		if( data.state === 'pending' ) return [ { kind: 'p', items: [ { kind: 'spin' }, data.message ] } ]
		return $bog_agentalfa_alfa_web_tags_blocks( data )
	}

	export class $bog_agentalfa_alfa_web_company_tags extends $bog_agentalfa_alfa_web_doc {

		api() {
			return null as any as $bog_agentalfa_alfa_web_api
		}

		id() {
			return ''
		}

		override blocks(): Block[] {
			try {
				const data = this.api().live< any >( `/companies/${ encodeURIComponent( this.id() ) }/tags` )
				return $bog_agentalfa_alfa_web_tags_blocks_or_wait( data )
			} catch( error: any ) {
				$mol_fail_catch( error )
				return [ { kind: 'alert', text: `Теги по новой системе недоступны: ${ error.message }` } ]
			}
		}

	}

}
