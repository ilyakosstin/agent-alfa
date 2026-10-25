namespace $ {

	export class $bog_agentalfa_alfa_web_stream extends $mol_object {

		source!: EventSource

		static open( uri: string, handle: ( event: $bog_agentalfa_alfa_web_dto_event ) => void ) {
			const stream = new this
			stream.source = new EventSource( uri )
			stream.source.onmessage = message => {
				const event = JSON.parse( message.data ) as $bog_agentalfa_alfa_web_dto_event
				handle( event )
				if( event.kind === 'status' ) stream.source.close()
			}
			stream.source.onerror = () => stream.source.close()
			return stream
		}

		destructor() {
			this.source?.close()
		}

	}

}
