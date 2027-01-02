#if canImport(UIKit)
  import SwiftUI
  import UIKit

  public struct SelectedText {
    public let text: String
    public let images: [UIImage]
    public let url: URL?

    public init(text: String, images: [UIImage], url: URL? = nil) {
      self.text = text
      self.images = images
      self.url = url
    }

    var isEmpty: Bool {
      text.isEmpty && images.isEmpty
    }
  }

  extension NSAttributedString {
    var images: [UIImage] {
      var images: [UIImage] = []
      enumerateAttribute(.textual.attachment, in: NSRange(location: 0, length: length)) { value, _, _ in
        guard let attachment = value as? AnyAttachment, attachment.base is ImageAttachment,
          let data = attachment.pngData(), let image = UIImage(data: data)
        else { return }
        images.append(image)
      }
      return images
    }

    var firstLinkURL: URL? {
      var resolved: URL?
      enumerateAttribute(.link, in: NSRange(location: 0, length: length)) { value, _, stop in
        if let linkURL = value as? URL {
          resolved = linkURL
          stop.pointee = true
        } else if let linkString = value as? String, let linkURL = URL(string: linkString) {
          resolved = linkURL
          stop.pointee = true
        }
      }
      return resolved
    }
  }

  public struct TextSelectionMenu: Equatable {
    public let key: AnyHashable
    public let items: @MainActor (SelectedText) -> [UIMenuElement]

    public init(key: some Hashable, items: @escaping @MainActor (SelectedText) -> [UIMenuElement]) {
      self.key = AnyHashable(key)
      self.items = items
    }

    public static func == (lhs: Self, rhs: Self) -> Bool {
      lhs.key == rhs.key
    }

    @MainActor
    public static func composedEditMenu(
      appItems: [UIMenuElement],
      suggestedActions: [UIMenuElement]
    ) -> UIMenu {
      var standardEditItems: [UIMenuElement] = []
      var remainingSuggested: [UIMenuElement] = []

      for element in suggestedActions {
        if let submenu = element as? UIMenu, submenu.identifier == .standardEdit {
          standardEditItems.append(contentsOf: submenu.children)
        } else if let submenu = element as? UIMenu,
                  submenu.options.contains(.displayInline),
                  submenu.preferredElementSize != .large,
                  submenu.children.count < 2 {
          remainingSuggested.append(contentsOf: submenu.children)
        } else {
          remainingSuggested.append(element)
        }
      }

      var mergedAppItems = appItems
      if !standardEditItems.isEmpty {
        if let firstSubmenu = mergedAppItems.first as? UIMenu,
           firstSubmenu.options.contains(.displayInline),
           firstSubmenu.preferredElementSize == .large {
          let updatedGroup = UIMenu(
            title: firstSubmenu.title,
            options: firstSubmenu.options,
            children: standardEditItems + firstSubmenu.children
          )
          mergedAppItems[0] = updatedGroup
        } else {
          mergedAppItems.insert(contentsOf: standardEditItems, at: 0)
        }
      }

      return UIMenu(children: mergedAppItems + remainingSuggested)
    }
  }

  extension EnvironmentValues {
    @Entry public var textualSelectionMenu: TextSelectionMenu? = nil
  }
#endif
