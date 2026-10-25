namespace $ {

	export const $bog_agentalfa_alfa_web_parser_statuses = [
		'discovered', 'fetched', 'extracted', 'prefiltered', 'header_done', 'body_done', 'filtered_out',
		'duplicate_url', 'duplicate_exact', 'too_old',
		'failed_fetch', 'failed_extraction', 'failed_header', 'failed_body',
	]

	export function $bog_agentalfa_alfa_web_parser_status_tone( status: string ) {
		if( status === 'body_done' ) return 'positive'
		if( status.startsWith( 'failed_' ) ) return 'negative'
		if( status.startsWith( 'duplicate_' ) ) return 'attention'
		if( status === 'filtered_out' || status === 'too_old' ) return 'neutral'
		return 'info'
	}

	export function $bog_agentalfa_alfa_web_parser_status_color( status: string ) {
		const name = $bog_agentalfa_alfa_web_parser_statuses.includes( status ) ? status : 'unknown'
		return `var(--bog_agentalfa_alfa_web_status_${ name }, var(--mol_theme_shade))`
	}

	export function $bog_agentalfa_alfa_web_parser_format_int( value: number | null | undefined ) {
		if( value === null || value === undefined || !Number.isFinite( value ) ) return '—'
		const sign = value < 0 ? '−' : ''
		const digits = String( Math.round( Math.abs( value ) ) )
		return sign + digits.replace( /\B(?=(\d{3})+(?!\d))/g, '\u00a0' )
	}

	export function $bog_agentalfa_alfa_web_parser_format_rub( value: number | null | undefined ) {
		if( value === null || value === undefined || !Number.isFinite( value ) ) return '—'
		const cents = Math.round( Math.abs( value ) * 100 )
		const whole = $bog_agentalfa_alfa_web_parser_format_int( Math.floor( cents / 100 ) )
		const frac = String( cents % 100 ).padStart( 2, '0' )
		return ( value < 0 ? '−' : '' ) + whole + ',' + frac + '\u00a0₽'
	}

	export function $bog_agentalfa_alfa_web_parser_format_percent( share: number | null | undefined ) {
		if( share === null || share === undefined || !Number.isFinite( share ) ) return '—'
		return Math.round( share * 100 ) + '%'
	}

	export function $bog_agentalfa_alfa_web_parser_format_score( value: number | null | undefined ) {
		if( value === null || value === undefined || !Number.isFinite( value ) ) return '—'
		return value.toFixed( 2 )
	}

	export function $bog_agentalfa_alfa_web_parser_format_datetime(
		iso: string | null | undefined,
		offset_min = iso ? - new Date( iso ).getTimezoneOffset() : 0,
	) {
		if( !iso ) return '—'
		const time = Date.parse( iso )
		if( Number.isNaN( time ) ) return iso
		const date = new Date( time + offset_min * 60_000 )
		const pad = ( n: number )=> String( n ).padStart( 2, '0' )
		return `${ pad( date.getUTCDate() ) }.${ pad( date.getUTCMonth() + 1 ) }.${ date.getUTCFullYear() } ${ pad( date.getUTCHours() ) }:${ pad( date.getUTCMinutes() ) }`
	}

	export function $bog_agentalfa_alfa_web_parser_format_ago( iso: string | null | undefined, now: number ) {
		if( !iso ) return 'никогда'
		const time = Date.parse( iso )
		if( Number.isNaN( time ) ) return iso
		const min = Math.floor( ( now - time ) / 60_000 )
		if( min < 1 ) return 'только что'
		if( min < 60 ) return `${ min } мин назад`
		const hours = Math.floor( min / 60 )
		if( hours < 24 ) return `${ hours } ч назад`
		return `${ Math.floor( hours / 24 ) } д назад`
	}

	export function $bog_agentalfa_alfa_web_parser_format_day( day: string ) {
		const [ , month, date ] = day.split( '-' )
		return month && date ? `${ date }.${ month }` : day
	}

	export function $bog_agentalfa_alfa_web_parser_query( params: Record< string, string | number | null | undefined > ) {
		const pairs = [] as string[]
		for( const [ key, value ] of Object.entries( params ) ) {
			if( value === null || value === undefined || value === '' ) continue
			if( typeof value === 'number' && !Number.isFinite( value ) ) continue
			pairs.push( encodeURIComponent( key ) + '=' + encodeURIComponent( String( value ) ) )
		}
		return pairs.length ? '?' + pairs.join( '&' ) : ''
	}

	export function $bog_agentalfa_alfa_web_parser_taxonomy_label( description: string | undefined, max = 48 ) {
		if( !description ) return ''
		const cut = description.split( /\s[—(]|\.\s|\.$/ )[ 0 ].trim()
		return cut.length > max ? cut.slice( 0, max - 1 ).trimEnd() + '…' : cut
	}

}
