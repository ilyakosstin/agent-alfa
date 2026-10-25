namespace $ {

	export type $bog_agentalfa_alfa_web_parser_highlight_mark = {
		start: number | null | undefined
		end: number | null | undefined
		kind?: string
		hint?: string
	}

	export type $bog_agentalfa_alfa_web_parser_highlight_segment = {
		start: number
		end: number
		kinds: string[]
		hints: string[]
	}

	export const $bog_agentalfa_alfa_web_parser_highlight_kinds = [ 'fact', 'forecast', 'opinion' ]

	function kind_rank( kind: string ) {
		const index = $bog_agentalfa_alfa_web_parser_highlight_kinds.indexOf( kind )
		return index < 0 ? $bog_agentalfa_alfa_web_parser_highlight_kinds.length : index
	}

	export function $bog_agentalfa_alfa_web_parser_highlight(
		length: number,
		marks: readonly $bog_agentalfa_alfa_web_parser_highlight_mark[],
	) {
		const valid = [] as { start: number, end: number, kind: string, hint: string }[]
		for( const mark of marks ) {
			if( typeof mark.start !== 'number' || typeof mark.end !== 'number' ) continue
			if( !Number.isFinite( mark.start ) || !Number.isFinite( mark.end ) ) continue
			const start = Math.max( 0, Math.min( length, Math.floor( mark.start ) ) )
			const end = Math.max( 0, Math.min( length, Math.floor( mark.end ) ) )
			if( start >= end ) continue
			valid.push( { start, end, kind: mark.kind || 'fact', hint: mark.hint ?? '' } )
		}

		const points = [ ... new Set( [ 0, length, ... valid.flatMap( mark => [ mark.start, mark.end ] ) ] ) ]
			.sort( ( a, b )=> a - b )

		const segments = [] as $bog_agentalfa_alfa_web_parser_highlight_segment[]
		for( let i = 0; i < points.length - 1; ++i ) {
			const start = points[ i ]
			const end = points[ i + 1 ]
			const cover = valid.filter( mark => mark.start <= start && mark.end >= end )
			const kinds = [ ... new Set( cover.map( mark => mark.kind ) ) ]
				.sort( ( a, b )=> kind_rank( a ) - kind_rank( b ) || a.localeCompare( b ) )
			const hints = cover.map( mark => mark.hint ).filter( Boolean )
			segments.push( { start, end, kinds, hints } )
		}

		return segments
	}

}
