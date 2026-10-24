namespace $.$$ {

	type Node = Exclude< $bog_agentalfa_panel_doc_inline, string > | $bog_agentalfa_panel_doc_block
		| { kind: 'row', row: $bog_agentalfa_panel_doc_row, cells: string[][], detail: string[] }
		| { kind: 'head', cells: string[] }

	/** Рендерер документа из блоков: страницы описывают содержимое данными, а не деревом компонентов. */
	export class $bog_agentalfa_panel_doc extends $.$bog_agentalfa_panel_doc {

		/** Все узлы документа по id (id — путь от корня, стабилен между пересчётами). */
		@ $mol_mem
		index() {
			const map = new Map< string, any >()
			const inline = ( id: string, item: $bog_agentalfa_panel_doc_inline ) => {
				map.set( id, typeof item === 'string' ? { kind: 'text', text: item } : item )
				return id
			}
			const block = ( id: string, item: $bog_agentalfa_panel_doc_block ): string => {
				switch( item.kind ) {
					case 'p': map.set( id, { ... item, ids: item.items.map( ( x, i ) => inline( `${ id }.${ i }`, x ) ) } ); break
					case 'section': map.set( id, {
						... item,
						tool_ids: ( item.tools ?? [] ).map( ( x, i ) => inline( `${ id }.t${ i }`, x ) ),
						ids: item.blocks.map( ( x, i ) => block( `${ id }.${ i }`, x ) ),
					} ); break
					case 'expander': map.set( id, { ... item, ids: item.blocks.map( ( x, i ) => block( `${ id }.${ i }`, x ) ) } ); break
					case 'json': map.set( id, { kind: 'expander', title: item.title, ids: [ block( `${ id }.0`, { kind: 'pre', text: $bog_agentalfa_panel_doc_json( item.value ) } ) ] } ); break
					case 'table': {
						const ids: string[] = []
						if( item.head ) {
							map.set( `${ id }.h`, { kind: 'head', cells: item.head.map( ( x, i ) => inline( `${ id }.h.${ i }`, x ) ) } )
							ids.push( `${ id }.h` )
						}
						item.rows.forEach( ( row, r ) => {
							const rid = `${ id }.r${ r }`
							const cells = row.cells.map( ( cell, c ) => cell.map( ( x, i ) => inline( `${ rid }.c${ c }.${ i }`, x ) ) )
							const detail = row.open && row.detail ? row.detail.map( ( x, i ) => block( `${ rid }.d.${ i }`, x ) ) : []
							map.set( rid, { kind: 'row', row, cells, detail } )
							ids.push( rid )
							if( detail.length ) ids.push( `${ rid }.d` )
						} )
						map.set( id, { ... item, ids } )
						break
					}
					default: map.set( id, item )
				}
				return id
			}
			this.blocks().forEach( ( item, i ) => block( `b${ i }`, item as $bog_agentalfa_panel_doc_block ) )
			return map
		}

		node( id: string ) {
			return this.index().get( id ) as any
		}

		override rows() {
			return this.blocks().map( ( _, i ) => this.view( `b${ i }` ) )
		}

		view( id: string ): $mol_view {
			if( id.endsWith( '.d' ) ) return this.Detail( id )
			const node = this.node( id ) as Node
			switch( node.kind ) {
				case 'h': return this.Heading( id )
				case 'p': return this.Line( id )
				case 'pre': return this.Pre( id )
				case 'alert': return this.Alert( id )
				case 'table': return this.Table( id )
				case 'head': return this.Head( id )
				case 'row': return this.Row( id )
				case 'section': return this.Section( id )
				case 'expander': return this.Expander( id )
				case 'view': return node.view
				case 'text': return this.Text( id )
				case 'tag': return this.Tag( id )
				case 'link': return this.Link( id )
				case 'bar': return this.Bar( id )
				case 'levels': return this.Levels( id )
				case 'button': return node.major ? this.Major( id ) : this.Button( id )
				case 'string': return this.String( id )
				case 'number': return this.Number( id )
				case 'textarea': return this.Textarea( id )
				case 'select': return this.Select( id )
				case 'check': return this.Check( id )
				case 'stat': return this.Stat( id )
				case 'spin': return this.Spin( id )
				default: return this.Text( id )
			}
		}

		override text( id: string ) {
			const node = this.node( id )
			return node?.text ?? node?.title ?? node?.label ?? ''
		}

		override text_style( id: string ) {
			return this.node( id )?.style ?? ''
		}

		override tone( id: string ) {
			return this.node( id )?.tone ?? ''
		}

		override items( id: string ) {
			return ( this.node( id ).ids as string[] ).map( x => this.view( x ) )
		}

		override children( id: string ) {
			const ids: string[] = id.endsWith( '.d' ) ? this.node( id.slice( 0, -2 ) ).detail : this.node( id ).ids
			return ids.map( x => this.view( x ) )
		}

		override tools( id: string ) {
			return ( this.node( id ).tool_ids as string[] ).map( x => this.view( x ) )
		}

		override table_columns( id: string ) {
			const node = this.node( id )
			const count = Math.max( node.head?.length ?? 0, ... ( node.rows as $bog_agentalfa_panel_doc_row[] ).map( r => r.cells.length ), 1 )
			return `repeat(${ count }, auto)`
		}

		override table_rows( id: string ) {
			return ( this.node( id ).ids as string[] ).map( x => this.view( x ) )
		}

		override head_cells( id: string ) {
			return ( this.node( id ).cells as string[] ).map( x => this.Head_cell( x ) )
		}

		override row_cells( id: string ) {
			return ( this.node( id ).cells as string[][] ).map( ( _, c ) => this.Cell( `${ id }.c${ c }` ) )
		}

		cell_ids( id: string ) {
			const [ row, c ] = [ id.slice( 0, id.lastIndexOf( '.c' ) ), Number( id.slice( id.lastIndexOf( '.c' ) + 2 ) ) ]
			return this.node( row ).cells[ c ] as string[]
		}

		override cell_items( id: string ) {
			return this.cell_ids( id ).map( x => this.view( x ) )
		}

		override row_open( id: string ) {
			return !!this.node( id ).row.open
		}

		override row_dim( id: string ) {
			return !!this.node( id ).row.dim
		}

		override row_clickable( id: string ) {
			return !!this.node( id ).row.click
		}

		override row_click( id: string, event?: Event ) {
			const target = event?.target as Element | undefined
			if( target?.closest?.( 'a, button, [mol_button], input, textarea' ) ) return null
			this.node( id ).row.click?.()
			return null
		}

		override link_arg( id: string ) {
			return this.node( id ).arg ?? {}
		}

		override link_uri( id: string ) {
			const node = this.node( id )
			return node.uri ?? ( node.arg ? this.$.$mol_state_arg.link( node.arg ) : '' )
		}

		override bar_value( id: string ) {
			return this.node( id ).value
		}

		override bar_max( id: string ) {
			return this.node( id ).max ?? 1
		}

		override bar_width( id: string ) {
			return this.node( id ).width ?? 120
		}

		override bar_marks( id: string ) {
			return this.node( id ).marks ?? []
		}

		override level( id: string ) {
			return this.node( id ).level
		}

		override levels_max( id: string ) {
			return this.node( id ).max ?? 4
		}

		override enabled( id: string ) {
			return this.node( id ).enabled ?? true
		}

		override click( id: string ) {
			$mol_wire_async( this.node( id ) ).click()
			return null
		}

		override value( id: string, next?: string ) {
			const node = this.node( id )
			if( next !== undefined ) node.set( next )
			return node.value ?? ''
		}

		override number( id: string, next?: number ) {
			const node = this.node( id )
			if( next !== undefined ) node.set( next )
			return node.value ?? 0
		}

		override options( id: string ) {
			return this.node( id ).options
		}

		override checked( id: string, next?: boolean ) {
			const node = this.node( id )
			if( next !== undefined ) node.set( next )
			return node.checked
		}

		override stat_value( id: string ) {
			return this.node( id ).value
		}

	}

}
