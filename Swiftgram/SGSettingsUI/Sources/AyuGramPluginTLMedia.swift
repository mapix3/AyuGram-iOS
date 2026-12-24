import Foundation
import Postbox
import TelegramCore

extension AyuGramPluginTL {
    private func stripped(_ data: Data?) -> Object? {
        guard let data, !data.isEmpty else {
            return nil
        }
        return self.object("photoStrippedSize", ["type": "i", "bytes": self.bytes(data)])
    }

    private func size(_ representation: TelegramMediaImageRepresentation) -> Object? {
        let type: String
        let size: Int32
        if let resource = representation.resource as? CloudPhotoSizeMediaResource {
            type = resource.sizeSpec
            size = Int32(clamping: resource.size ?? 0)
        } else if let resource = representation.resource as? CloudDocumentSizeMediaResource {
            type = resource.sizeSpec
            size = 0
        } else {
            let side = max(representation.dimensions.width, representation.dimensions.height)
            type = side <= 100 ? "s" : side <= 320 ? "m" : side <= 800 ? "x" : side <= 1280 ? "y" : "w"
            size = Int32(clamping: representation.resource.size ?? 0)
        }
        if !representation.progressiveSizes.isEmpty {
            return self.object("photoSizeProgressive", [
                "type": type, "w": representation.dimensions.width, "h": representation.dimensions.height, "sizes": representation.progressiveSizes
            ])
        }
        return self.object("photoSize", ["type": type, "w": representation.dimensions.width, "h": representation.dimensions.height, "size": size])
    }

    func photo(_ image: TelegramMediaImage, date: Int32 = 0) -> Object? {
        var id = image.imageId.id
        var accessHash: Int64 = 0
        var fileReference: Data?
        var datacenterId = 0
        if case let .cloud(imageId, hash, reference)? = image.reference {
            id = imageId
            accessHash = hash
            fileReference = reference
        }
        for representation in image.representations {
            if let resource = representation.resource as? CloudPhotoSizeMediaResource {
                datacenterId = resource.datacenterId
                if accessHash == 0 {
                    id = resource.photoId
                    accessHash = resource.accessHash
                }
                fileReference = fileReference ?? resource.fileReference
            }
        }
        var sizes: [Object] = []
        if let value = self.stripped(image.immediateThumbnailData) {
            sizes.append(value)
        }
        sizes.append(contentsOf: image.representations.compactMap(self.size))
        let videos = image.videoRepresentations.map { video in
            return self.object("videoSize", [
                "type": (video.resource as? CloudPhotoSizeMediaResource)?.sizeSpec ?? "u", "w": video.dimensions.width, "h": video.dimensions.height,
                "size": Int32(clamping: video.resource.size ?? 0), "video_start_ts": video.startTimestamp
            ])
        }
        return self.object("photo", [
            "has_stickers": self.flag(image.flags.contains(.hasStickers)),
            "id": self.long(id),
            "access_hash": self.long(accessHash),
            "file_reference": self.bytes(fileReference ?? Data()),
            "date": date,
            "sizes": sizes,
            "video_sizes": self.filled(videos),
            "dc_id": datacenterId
        ])
    }

    private func stickers(_ reference: StickerPackReference?) -> Object {
        switch reference {
        case let .id(id, accessHash):
            return self.object("inputStickerSetID", ["id": self.long(id), "access_hash": self.long(accessHash)])
        case let .name(name):
            return self.object("inputStickerSetShortName", ["short_name": name])
        case .animatedEmoji:
            return self.object("inputStickerSetAnimatedEmoji")
        case let .dice(emoji):
            return self.object("inputStickerSetDice", ["emoticon": emoji])
        default:
            return self.object("inputStickerSetEmpty")
        }
    }

    private func attribute(_ value: TelegramMediaFileAttribute) -> Object? {
        switch value {
        case let .FileName(fileName):
            return self.object("documentAttributeFilename", ["file_name": fileName])
        case let .ImageSize(size):
            return self.object("documentAttributeImageSize", ["w": size.width, "h": size.height])
        case .Animated:
            return self.object("documentAttributeAnimated")
        case .HasLinkedStickers:
            return self.object("documentAttributeHasStickers")
        case let .Sticker(displayText, packReference, maskData):
            return self.object("documentAttributeSticker", [
                "mask": self.flag(maskData != nil), "alt": displayText, "stickerset": self.stickers(packReference),
                "mask_coords": maskData.flatMap({ self.object("maskCoords", ["n": $0.n, "x": $0.x, "y": $0.y, "zoom": $0.zoom]) })
            ])
        case let .CustomEmoji(isPremium, isSingleColor, alt, packReference):
            return self.object("documentAttributeCustomEmoji", [
                "free": self.flag(!isPremium), "text_color": self.flag(isSingleColor), "alt": alt, "stickerset": self.stickers(packReference)
            ])
        case let .Video(duration, size, flags, preloadSize, coverTime, videoCodec):
            return self.object("documentAttributeVideo", [
                "round_message": self.flag(flags.contains(.instantRoundVideo)), "supports_streaming": self.flag(flags.contains(.supportsStreaming)),
                "nosound": self.flag(flags.contains(.isSilent)), "duration": duration, "w": size.width, "h": size.height,
                "preload_prefix_size": preloadSize, "video_start_ts": coverTime, "video_codec": videoCodec
            ])
        case let .Audio(isVoice, duration, title, performer, waveform):
            return self.object("documentAttributeAudio", [
                "voice": self.flag(isVoice), "duration": duration, "title": title, "performer": performer, "waveform": self.bytes(waveform)
            ])
        default:
            return nil
        }
    }

    func document(_ file: TelegramMediaFile, date: Int32 = 0) -> Object {
        let resource = file.resource as? CloudDocumentMediaResource
        var thumbs: [Object] = []
        if let value = self.stripped(file.immediateThumbnailData) {
            thumbs.append(value)
        }
        thumbs.append(contentsOf: file.previewRepresentations.compactMap(self.size))
        let videos = file.videoThumbnails.map { video in
            return self.object("videoSize", [
                "type": (video.resource as? CloudDocumentSizeMediaResource)?.sizeSpec ?? "v", "w": video.dimensions.width, "h": video.dimensions.height,
                "size": Int32(clamping: video.resource.size ?? 0)
            ])
        }
        return self.object("document", [
            "id": self.long(resource?.fileId ?? file.fileId.id),
            "access_hash": self.long(resource?.accessHash ?? 0),
            "file_reference": self.bytes(resource?.fileReference ?? Data()),
            "date": date,
            "mime_type": file.mimeType,
            "size": self.long(file.size ?? 0),
            "thumbs": self.filled(thumbs),
            "video_thumbs": self.filled(videos),
            "dc_id": resource?.datacenterId ?? 0,
            "attributes": file.attributes.compactMap(self.attribute)
        ])
    }

    private func webpage(_ value: TelegramMediaWebpage) -> Object {
        switch value.content {
        case let .Pending(date, url):
            return self.object("webPagePending", ["id": self.long(value.webpageId.id), "url": url, "date": date])
        case let .Loaded(content):
            return self.object("webPage", [
                "has_large_media": self.flag(content.isMediaLargeByDefault ?? false),
                "video_cover_photo": self.flag(content.imageIsVideoCover),
                "id": self.long(value.webpageId.id),
                "url": content.url,
                "display_url": content.displayUrl,
                "hash": content.hash,
                "type": content.type,
                "site_name": content.websiteName,
                "title": content.title,
                "description": content.text,
                "photo": content.image.flatMap({ self.photo($0) }),
                "embed_url": content.embedUrl,
                "embed_type": content.embedUrl == nil ? nil : content.embedType ?? "",
                "embed_width": content.embedSize?.width,
                "embed_height": content.embedSize?.height,
                "duration": content.duration,
                "author": content.author,
                "document": content.file.flatMap({ self.document($0) })
            ])
        }
    }

    private func point(_ map: TelegramMediaMap) -> Object {
        return self.object("geoPoint", [
            "long": map.longitude, "lat": map.latitude, "access_hash": "0", "accuracy_radius": map.accuracyRadius.flatMap({ Int32(clamping: Int64($0)) })
        ])
    }

    private func rich(_ text: String, _ entities: [MessageTextEntity]) -> Object {
        return self.object("textWithEntities", ["text": text, "entities": self.entities(entities)])
    }

    private func poll(_ poll: TelegramMediaPoll) -> Object {
        let isMultiple: Bool
        let isQuiz: Bool
        switch poll.kind {
        case let .poll(multipleAnswers):
            isMultiple = multipleAnswers
            isQuiz = false
        case let .quiz(multipleAnswers):
            isMultiple = multipleAnswers
            isQuiz = true
        }
        return self.object("messageMediaPoll", [
            "poll": self.object("poll", [
                "id": self.long(poll.pollId.id),
                "closed": self.flag(poll.isClosed),
                "public_voters": self.flag(poll.publicity == .public),
                "multiple_choice": self.flag(isMultiple),
                "quiz": self.flag(isQuiz),
                "open_answers": self.flag(poll.openAnswers),
                "revoting_disabled": self.flag(poll.revotingDisabled),
                "shuffle_answers": self.flag(poll.shuffleAnswers),
                "hide_results_until_close": self.flag(poll.hideResultsUntilClose),
                "creator": self.flag(poll.isCreator),
                "subscribers_only": self.flag(poll.restrictToSubscribers),
                "question": self.rich(poll.text, poll.textEntities),
                "answers": poll.options.map({ option in
                    return self.object("pollAnswer", ["text": self.rich(option.text, option.entities), "option": self.bytes(option.opaqueIdentifier)])
                }),
                "close_period": poll.deadlineTimeout,
                "close_date": poll.deadlineDate,
                "hash": self.long(poll.pollHash)
            ]),
            "results": self.object("pollResults", [
                "results": poll.results.voters?.map({ item in
                    return self.object("pollAnswerVoters", [
                        "chosen": self.flag(item.selected), "correct": self.flag(item.isCorrect), "option": self.bytes(item.opaqueIdentifier),
                        "voters": item.count, "recent_voters": item.count == nil ? nil : item.recentVoters.map(self.peer)
                    ])
                }),
                "total_voters": poll.results.totalVoters,
                "recent_voters": self.filled(poll.results.recentVoters.map(self.peer)),
                "solution": poll.results.solution?.text,
                "solution_entities": poll.results.solution.flatMap({ self.entities($0.entities) })
            ])
        ])
    }

    func media(_ media: Media, message: Message, spoiler: Bool) -> Object? {
        let ttl = message.attributes.compactMap({ $0 as? AutoclearTimeoutMessageAttribute }).first?.timeout
        switch media {
        case let image as TelegramMediaImage:
            return self.object("messageMediaPhoto", [
                "spoiler": self.flag(spoiler), "live_photo": self.flag(image.video != nil), "photo": self.photo(image, date: message.timestamp),
                "ttl_seconds": ttl, "video": image.video.flatMap({ self.document($0, date: message.timestamp) })
            ])
        case let file as TelegramMediaFile:
            return self.object("messageMediaDocument", [
                "nopremium": self.flag(message.attributes.contains(where: { $0 is NonPremiumMessageAttribute })),
                "spoiler": self.flag(spoiler),
                "video": self.flag(file.isVideo && !file.isAnimated && !file.isInstantVideo),
                "round": self.flag(file.isInstantVideo),
                "voice": self.flag(file.isVoice),
                "document": self.document(file, date: message.timestamp),
                "video_cover": file.videoCover.flatMap({ self.photo($0, date: message.timestamp) }),
                "ttl_seconds": ttl
            ])
        case let webpage as TelegramMediaWebpage:
            var result = self.object("messageMediaWebPage", ["webpage": self.webpage(webpage)])
            for attribute in message.attributes {
                if let attribute = attribute as? WebpagePreviewMessageAttribute {
                    result["force_large_media"] = self.flag(attribute.forceLargeMedia == true)
                    result["force_small_media"] = self.flag(attribute.forceLargeMedia == false)
                    result["manual"] = self.flag(attribute.isManuallyAdded)
                    result["safe"] = self.flag(attribute.isSafe)
                }
            }
            return result
        case let map as TelegramMediaMap:
            if let period = map.liveBroadcastingTimeout {
                return self.object("messageMediaGeoLive", [
                    "geo": self.point(map), "heading": map.heading, "period": period, "proximity_notification_radius": map.liveProximityNotificationRadius
                ])
            }
            if let venue = map.venue {
                return self.object("messageMediaVenue", [
                    "geo": self.point(map), "title": venue.title, "address": venue.address ?? "", "provider": venue.provider ?? "",
                    "venue_id": venue.id ?? "", "venue_type": venue.type ?? ""
                ])
            }
            return self.object("messageMediaGeo", ["geo": self.point(map)])
        case let contact as TelegramMediaContact:
            return self.object("messageMediaContact", [
                "phone_number": contact.phoneNumber, "first_name": contact.firstName, "last_name": contact.lastName,
                "vcard": contact.vCardData ?? "", "user_id": contact.peerId.flatMap(self.raw) ?? "0"
            ])
        case let dice as TelegramMediaDice:
            return self.object("messageMediaDice", ["value": dice.value ?? 0, "emoticon": dice.emoji])
        case let poll as TelegramMediaPoll:
            return self.poll(poll)
        case let game as TelegramMediaGame:
            return self.object("messageMediaGame", ["game": self.object("game", [
                "id": self.long(game.gameId), "access_hash": self.long(game.accessHash), "short_name": game.name, "title": game.title,
                "description": game.description, "photo": game.image.flatMap({ self.photo($0) }) ?? self.object("photoEmpty", ["id": "0"]),
                "document": game.file.flatMap({ self.document($0) })
            ])])
        case let invoice as TelegramMediaInvoice:
            return self.object("messageMediaInvoice", [
                "shipping_address_requested": self.flag(invoice.flags.contains(.shippingAddressRequested)), "test": self.flag(invoice.flags.contains(.isTest)),
                "title": invoice.title, "description": invoice.description, "receipt_msg_id": invoice.receiptMessageId?.id,
                "currency": invoice.currency, "total_amount": self.long(invoice.totalAmount), "start_param": invoice.startParam
            ])
        case let story as TelegramMediaStory:
            return self.object("messageMediaStory", ["via_mention": self.flag(story.isMention), "peer": self.peer(story.storyId.peerId), "id": story.storyId.id])
        case let todo as TelegramMediaTodo:
            return self.object("messageMediaToDo", [
                "todo": self.object("todoList", [
                    "others_can_append": self.flag(todo.flags.contains(.othersCanAppend)),
                    "others_can_complete": self.flag(todo.flags.contains(.othersCanComplete)),
                    "title": self.rich(todo.text, todo.textEntities),
                    "list": todo.items.map({ self.object("todoItem", ["id": $0.id, "title": self.rich($0.text, $0.entities)]) })
                ]),
                "completions": self.filled(todo.completions.map({ self.object("todoCompletion", ["id": $0.id, "completed_by": self.peer($0.completedBy), "date": $0.date]) }))
            ])
        case let paid as TelegramMediaPaidContent:
            return self.object("messageMediaPaidMedia", ["stars_amount": self.long(paid.amount), "extended_media": [String]()])
        case is TelegramMediaExpiredContent:
            return self.object("messageMediaPhoto", ["ttl_seconds": ttl ?? 1])
        case is TelegramMediaUnsupported:
            return self.object("messageMediaUnsupported")
        default:
            return nil
        }
    }
}
